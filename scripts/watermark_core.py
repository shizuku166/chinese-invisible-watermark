# -*- coding: utf-8 -*-
"""
水印核心模块（完全本地）
模式 A：短数字/ID 嵌入 TrustMark（抗压缩/截图）+ SQLite 本地中文库映射
模式 B：LSB 直接嵌入中文 UTF-8（容量大，但仅 PNG 无损有效）

本模块只提供"加水印"能力，不提供去水印功能。
"""
import os
import sqlite3
import datetime

os.environ.setdefault("PYTHONUTF8", "1")

from PIL import Image
import numpy as np
import torch
from trustmark import TrustMark

# ---------- 路径：基于本文件位置自动推算，整个目录可任意移动 ----------
# scripts/ 的上一级就是项目根目录
_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
APP_ROOT = os.path.dirname(_SCRIPTS_DIR)
DATA_DIR = os.path.join(APP_ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "watermark.db")
os.makedirs(DATA_DIR, exist_ok=True)

# ---------- 本地中文库 ----------
def db_init():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS entries (
        id TEXT PRIMARY KEY,
        text TEXT NOT NULL,
        note TEXT DEFAULT '',
        created_at TEXT NOT NULL
    )""")
    con.commit()
    con.close()

db_init()

def db_put(text, note="", custom_id=None):
    """存入中文，返回短 ID（默认随机 6 位数字）"""
    import random
    con = sqlite3.connect(DB_PATH)
    if custom_id:
        wid = str(custom_id)
    else:
        while True:
            wid = "".join(random.choice("0123456789") for _ in range(6))
            if con.execute("SELECT 1 FROM entries WHERE id=?", (wid,)).fetchone() is None:
                break
    con.execute("INSERT OR REPLACE INTO entries VALUES (?,?,?,?)",
                (wid, text, note, datetime.datetime.now().isoformat(timespec="seconds")))
    con.commit()
    con.close()
    return wid

def db_get(wid):
    con = sqlite3.connect(DB_PATH)
    row = con.execute("SELECT text,note,created_at FROM entries WHERE id=?", (str(wid),)).fetchone()
    con.close()
    return row

def db_list():
    con = sqlite3.connect(DB_PATH)
    rows = con.execute("SELECT id,text,note,created_at FROM entries ORDER BY created_at DESC").fetchall()
    con.close()
    return rows

def db_delete(wid):
    con = sqlite3.connect(DB_PATH)
    con.execute("DELETE FROM entries WHERE id=?", (str(wid),))
    con.commit()
    con.close()

# ---------- TrustMark ID 编解码（use_ECC=False + 三重冗余） ----------
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
_tm = None

def get_tm():
    global _tm
    if _tm is None:
        # loadRemover=False：本工具不提供去水印功能，不加载去水印模型
        _tm = TrustMark(verbose=False, model_type="Q", device=DEVICE,
                        use_ECC=False, loadRemover=False, loadBBoxDetector=False)
    return _tm

MAGIC = "101010"      # 6 bit 魔数，降低误检
ID_BITS = 20          # 20 bit ID -> 最多 1048575
SUM_BITS = 6          # 6 bit 校验和
SLOT = len(MAGIC) + ID_BITS + SUM_BITS   # 32 bit
COPIES = 3            # 3 份 -> 96 bit
PAYLOAD_BITS = SLOT * COPIES                          # 96 bit

def _checksum(bits):
    return format(sum(int(b) << (i % SUM_BITS) for i, b in enumerate(bits)) % (1 << SUM_BITS), f"0{SUM_BITS}b")

def id_to_bits(wid):
    n = int(wid)
    if n >= (1 << ID_BITS):
        raise ValueError(f"ID 超出范围（最大 {(1<<ID_BITS)-1}）")
    body = format(n, f"0{ID_BITS}b")
    slot = MAGIC + body + _checksum(body)
    return (slot * COPIES) + "0" * (100 - PAYLOAD_BITS)

def bits_to_id(bits):
    # 三重多数表决纠错
    slots = [bits[i*SLOT:(i+1)*SLOT] for i in range(COPIES)]
    voted = ""
    for pos in range(SLOT):
        vals = [s[pos] for s in slots]
        voted += "1" if vals.count("1") >= 2 else "0"
    if not voted.startswith(MAGIC):
        return None
    body, ck = voted[len(MAGIC):-SUM_BITS], voted[-SUM_BITS:]
    if _checksum(body) != ck:
        return None
    return str(int(body, 2)).zfill(6)

# ---------- 模式 A：ID 嵌入/提取 ----------
def embed_id(img, wid):
    tm = get_tm()
    cover = img.convert("RGB")
    bits = id_to_bits(wid)
    return tm.encode(cover, bits, MODE="binary")

def extract_id(img, rotation=True):
    """提取ID。rotation=True 时自动尝试 0/90/180/270 四个方向。"""
    tm = get_tm()
    cover = img.convert("RGB")
    cands = [cover]
    if rotation:
        cands += [cover.transpose(Image.ROTATE_90),
                  cover.transpose(Image.ROTATE_180),
                  cover.transpose(Image.ROTATE_270)]
    for im in cands:
        bits, present, _ = tm.decode(im, MODE="binary")
        if not bits:
            continue
        wid = bits_to_id(bits)   # 有魔数+校验和校验，误报率极低
        if wid is not None:
            return wid
    return None

# ---------- 模式 N：纯数字直嵌（BCD） ----------
# 大容量：7bit魔数 + 5bit长度 + 4bit/数字 + 6bit校验，最多 20 位
# 注：早期版本无魔数/校验，实测对干净图片有约 6% 误报率，已修复
NUM_MAX_LEN = 20
NUM_LEN_BITS = 5
NUM_MAGIC = "1011010"      # 7bit 魔数，把误报概率降到 1/128
NUM_SUM_BITS = 6

# 抗压缩版：BCH_5 纠错（61bit 数据），内含 6bit魔数 + 4bit长度 + 4bit/数字 + 6bit校验
# 受 61bit 限制，最多 11 位数字
NUM_ROBUST_MAX_LEN = 11
NUM_ROBUST_DATA_BITS = 61

_tm_ecc = None
def get_tm_ecc():
    global _tm_ecc
    if _tm_ecc is None:
        _tm_ecc = TrustMark(verbose=False, model_type="Q", device=DEVICE,
                            use_ECC=True, encoding_type=1, loadRemover=False)
    return _tm_ecc

def _num_checksum(bits):
    return format(sum(int(b) << (i % NUM_SUM_BITS) for i, b in enumerate(bits)) % (1 << NUM_SUM_BITS),
                  f"0{NUM_SUM_BITS}b")

def digits_to_bits(s):
    s = str(s).strip()
    if not s.isdigit():
        raise ValueError("只能输入纯数字（0-9）")
    if len(s) > NUM_MAX_LEN:
        raise ValueError(f"最多支持 {NUM_MAX_LEN} 位数字")
    if len(s) == 0:
        raise ValueError("数字不能为空")
    body = format(len(s), f"0{NUM_LEN_BITS}b")
    for ch in s:
        body += format(int(ch), "04b")
    bits = NUM_MAGIC + body + _num_checksum(body)
    if len(bits) > 100:
        raise ValueError("内部错误：载荷超长")
    bits += "0" * (100 - len(bits))
    return bits

def bits_to_digits(bits):
    m = len(NUM_MAGIC)
    if not bits or len(bits) < m + NUM_LEN_BITS + NUM_SUM_BITS:
        return None
    if not bits.startswith(NUM_MAGIC):
        return None
    n = int(bits[m:m+NUM_LEN_BITS], 2)
    if n <= 0 or n > NUM_MAX_LEN:
        return None
    body_end = m + NUM_LEN_BITS + n*4
    body = bits[m:body_end]
    ck = bits[body_end:body_end+NUM_SUM_BITS]
    if len(body) != NUM_LEN_BITS + n*4 or len(ck) != NUM_SUM_BITS:
        return None
    if _num_checksum(body) != ck:
        return None
    digits_part = body[NUM_LEN_BITS:]
    out = ""
    for i in range(n):
        d = int(digits_part[i*4:(i+1)*4], 2)
        if d > 9:
            return None  # 数据损坏
        out += str(d)
    return out

# 抗压缩数字载荷布局（共 61 bit）：
#   6bit 魔数 + 4bit 长度 + 4bit/数字 + 6bit 校验
ROBUST_MAGIC = "110011"     # 6bit 魔数，把误报概率降到 1/64
ROBUST_LEN_BITS = 4         # 4bit -> 0~15
ROBUST_MAX_DIGITS = 11      # 受 61bit 限制，实际最多 11 位
ROBUST_SUM_BITS = 6

def _robust_checksum(bits):
    return format(sum(int(b) << (i % ROBUST_SUM_BITS) for i, b in enumerate(bits)) % (1 << ROBUST_SUM_BITS),
                  f"0{ROBUST_SUM_BITS}b")

def robust_digits_to_bits(s):
    s = str(s).strip()
    if not s.isdigit():
        raise ValueError("只能输入纯数字（0-9）")
    if len(s) > ROBUST_MAX_DIGITS:
        raise ValueError(f"抗压缩模式最多支持 {ROBUST_MAX_DIGITS} 位数字")
    if len(s) == 0:
        raise ValueError("数字不能为空")
    body = format(len(s), f"0{ROBUST_LEN_BITS}b")
    for ch in s:
        body += format(int(ch), "04b")
    bits = ROBUST_MAGIC + body + _robust_checksum(body)
    if len(bits) > NUM_ROBUST_DATA_BITS:
        raise ValueError("内部错误：载荷超长")
    bits += "0" * (NUM_ROBUST_DATA_BITS - len(bits))
    return bits

def robust_bits_to_digits(bits):
    if not bits or len(bits) < len(ROBUST_MAGIC) + ROBUST_LEN_BITS + ROBUST_SUM_BITS:
        return None
    if not bits.startswith(ROBUST_MAGIC):
        return None
    m = len(ROBUST_MAGIC)
    n = int(bits[m:m+ROBUST_LEN_BITS], 2)
    if n <= 0 or n > ROBUST_MAX_DIGITS:
        return None
    # body = 长度前缀 + 数字（与编码端 _robust_checksum 覆盖范围一致）
    body_end = m + ROBUST_LEN_BITS + n*4
    body = bits[m:body_end]
    ck = bits[body_end:body_end+ROBUST_SUM_BITS]
    if len(body) != ROBUST_LEN_BITS + n*4 or len(ck) != ROBUST_SUM_BITS:
        return None
    if _robust_checksum(body) != ck:
        return None
    digits_part = body[ROBUST_LEN_BITS:]
    out = ""
    for i in range(n):
        d = int(digits_part[i*4:(i+1)*4], 2)
        if d > 9:
            return None
        out += str(d)
    return out

# 大容量模式无冗余，CPU/GPU 数值精度差异可能翻转个别 bit。
# 实测 strength=1.5 可把匹配率从 98% 提到 100%（PSNR 仍有 41dB，肉眼难辨）。
NUM_STRENGTH = 1.5

def embed_digits(img, digits, robust=False):
    cover = img.convert("RGB")
    if robust:
        return get_tm_ecc().encode(cover, robust_digits_to_bits(digits), MODE="binary")
    return get_tm().encode(cover, digits_to_bits(digits), MODE="binary", WM_STRENGTH=NUM_STRENGTH)

def extract_digits(img, robust=False, rotation=True):
    """提取数字。rotation=True 时自动尝试 0/90/180/270 四个方向（仅 robust 模式可靠）。"""
    cover = img.convert("RGB")
    cands = [cover]
    if rotation:
        cands += [cover.transpose(Image.ROTATE_90),
                  cover.transpose(Image.ROTATE_180),
                  cover.transpose(Image.ROTATE_270)]
    if robust:
        tm = get_tm_ecc()
        for im in cands:
            bits, present, _ = tm.decode(im, MODE="binary")
            if bits:
                d = robust_bits_to_digits(bits)
                # BCH 纠错+present 双重确认，只有 present 才接受（避免误报）
                if d is not None and present:
                    return d
        return None
    else:
        # 大容量模式无冗余，旋转自校正不可靠（易误报），只取正向
        tm = get_tm()
        bits, present, _ = tm.decode(cover, MODE="binary")
        if not bits:
            return None
        return bits_to_digits(bits)

# ---------- 模式 B：LSB 大容量中文 ----------
LSB_MAGIC = b"WMCN"   # 4 字节魔数

def lsb_capacity(img):
    w, h = img.size
    return (w * h * 3) // 8 - 8  # 留出 4+4 字节头

def embed_text_lsb(img, text):
    data = text.encode("utf-8")
    header = LSB_MAGIC + len(data).to_bytes(4, "big")
    payload = header + data
    cap = lsb_capacity(img)
    if len(payload) > cap:
        raise ValueError(f"文本太大：需要 {len(payload)} 字节，容量 {cap} 字节。请换更大图片或精简文字。")
    arr = np.array(img.convert("RGB")).copy()
    flat = arr.reshape(-1)
    for i, byte in enumerate(payload):
        for b in range(8):
            bit = (byte >> (7 - b)) & 1
            flat[i*8+b] = (flat[i*8+b] & 0xFE) | bit
    return Image.fromarray(arr)

def extract_text_lsb(img):
    arr = np.array(img.convert("RGB"))
    flat = arr.reshape(-1)
    def read_byte(i):
        v = 0
        for b in range(8):
            v = (v << 1) | int(flat[i*8+b] & 1)
        return v
    magic = bytes(read_byte(i) for i in range(4))
    if magic != LSB_MAGIC:
        return None
    n = int.from_bytes(bytes(read_byte(i) for i in range(4, 8)), "big")
    if n <= 0 or n > lsb_capacity(img):
        return None
    out = bytes(read_byte(8 + i) for i in range(n))
    return out.decode("utf-8", "replace")
