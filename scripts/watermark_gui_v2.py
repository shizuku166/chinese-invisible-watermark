# -*- coding: utf-8 -*-
"""
完全本地的隐形水印工具 v2（双模式）
模式A：短ID + 本地中文库（抗 JPEG/截图，中文映射）
模式B：LSB 大容量中文（仅 PNG，无损）
所有处理在本机完成，服务只监听 127.0.0.1，不上传任何数据。
"""
import os
import sys

os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

# 路径全部基于本文件位置推算，不写死盘符
_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
APP_ROOT = os.path.dirname(_SCRIPTS_DIR)
_TMP_DIR = os.path.join(APP_ROOT, "tmp")
os.makedirs(_TMP_DIR, exist_ok=True)
os.environ.setdefault("TMP", _TMP_DIR)
os.environ.setdefault("TEMP", _TMP_DIR)
sys.path.insert(0, _SCRIPTS_DIR)

import gradio as gr
from PIL import Image
import numpy as np
import watermark_core as wc

print("[Init] Loading watermark core...", flush=True)
wc.get_tm()
print("[Init] Ready.", flush=True)

def pil(x):
    if x is None:
        return None
    return x.convert("RGB") if isinstance(x, Image.Image) else Image.fromarray(np.array(x)).convert("RGB")

# ---- 模式 A ----
def a_embed(img, text, note):
    if img is None:
        return None, "请先上传图片"
    if not (text or "").strip():
        return None, "请输入要隐藏的中文信息"
    try:
        wid = wc.db_put(text.strip(), note or "")
        out = wc.embed_id(pil(img), wid)
        cap = wc.lsb_capacity(pil(img))
        return out, f"嵌入成功！ID={wid}（中文已存入本地库）。请另存为 PNG。"
    except Exception as e:
        return None, f"失败：{e}"

def a_extract(img):
    if img is None:
        return "请先上传图片"
    try:
        wid = wc.extract_id(pil(img))
        if not wid:
            return "未检测到水印"
        row = wc.db_get(wid)
        if row:
            return f"ID={wid}\n中文：{row[0]}\n备注：{row[1]}\n时间：{row[2]}"
        return f"检测到 ID={wid}，但本地库中无此记录（换机器需带上 data\\watermark.db）"
    except Exception as e:
        return f"失败：{e}"

# ---- 模式 N：纯数字 ----
def n_embed(img, digits, robust):
    if img is None:
        return None, "请先上传图片"
    try:
        out = wc.embed_digits(pil(img), digits, robust=bool(robust))
        mode = "抗压缩(11位)" if robust else "大容量(23位)"
        return out, f"嵌入成功！{mode}，{len(str(digits).strip())} 位数字。请另存为 PNG。"
    except Exception as e:
        return None, f"失败：{e}"

def n_extract(img, robust):
    if img is None:
        return "请先上传图片"
    try:
        d = wc.extract_digits(pil(img), robust=bool(robust))
        if d is None:
            return "未检测到数字水印（或图片被压缩过，可试试勾选/取消抗压缩）"
        return f"提取到的数字：{d}"
    except Exception as e:
        return f"失败：{e}"

# ---- 模式 B ----
def b_embed(img, text):
    if img is None:
        return None, "请先上传图片"
    if not (text or "").strip():
        return None, "请输入中文文本"
    try:
        out = wc.embed_text_lsb(pil(img), text)
        return out, f"嵌入成功！{len(text)} 字。必须保存为 PNG，转 JPEG/截图会丢失。"
    except Exception as e:
        return None, f"失败：{e}"

def b_extract(img):
    if img is None:
        return ""
    try:
        t = wc.extract_text_lsb(pil(img))
        return t if t else "未检测到 LSB 水印（或图片被压缩过）"
    except Exception as e:
        return f"失败：{e}"

def b_capacity(img):
    if img is None:
        return "上传图片后显示容量"
    return f"容量约 {wc.lsb_capacity(pil(img))} 字节 ≈ {wc.lsb_capacity(pil(img))//3} 个汉字"

# ---- 去水印 / 库管理 ----
def do_remove(img):
    if img is None:
        return None, "请先上传图片"
    try:
        return wc.remove_watermark(pil(img)), "已去除 TrustMark 水印（对 LSB 水印无效）"
    except Exception as e:
        return None, f"失败：{e}"

def list_db():
    rows = wc.db_list()
    if not rows:
        return "（空）"
    return "\n".join(f"{r[0]} | {r[1]} | {r[2]} | {r[3]}" for r in rows)

def add_db(wid, text, note):
    if not text.strip():
        return "请输入中文"
    try:
        w = wc.db_put(text.strip(), note or "", wid.strip() or None)
        return f"已存入 ID={w}"
    except Exception as e:
        return f"失败：{e}"

def del_db(wid):
    wc.db_delete(wid.strip())
    return f"已删除 {wid}"

with gr.Blocks(title="本地隐形水印工具 v2") as demo:
    gr.Markdown(
        "# 本地隐形水印工具 v2（中文 · 完全离线）\n"
        "所有处理在本机完成，图片不上传。\n\n"
        "- **模式A（推荐）**：嵌短ID，中文存本地库 → 抗JPEG/截图，换机器需带数据库文件\n"
        "- **纯数字**：最多23位数字直嵌（身份证/银行卡/手机号）→ 仅PNG\n"
        "- **模式B**：LSB直接嵌整段中文 → 容量大，但**必须PNG**，压缩即失效"
    )
    with gr.Tabs():
        with gr.Tab("① 模式A · 嵌入(抗压缩)"):
            with gr.Row():
                with gr.Column():
                    a_img = gr.Image(type="pil", format="png",label="原图")
                    a_text = gr.Textbox(label="要隐藏的中文", lines=3)
                    a_note = gr.Textbox(label="备注（可选）", lines=1)
                    a_btn = gr.Button("嵌入ID", variant="primary")
                with gr.Column():
                    a_out = gr.Image(type="pil", format="png",label="含水印图（存为PNG）")
                    a_msg = gr.Textbox(label="状态", interactive=False)
            a_btn.click(a_embed, [a_img, a_text, a_note], [a_out, a_msg])

        with gr.Tab("② 模式A · 提取中文"):
            with gr.Row():
                with gr.Column():
                    ax_img = gr.Image(type="pil", format="png",label="待检测图片")
                    ax_btn = gr.Button("提取中文", variant="primary")
                with gr.Column():
                    ax_out = gr.Textbox(label="结果", lines=5, interactive=False)
            ax_btn.click(a_extract, [ax_img], [ax_out])

        with gr.Tab("③ 纯数字"):
            gr.Markdown("**大容量模式：最多 23 位**（身份证/银行卡/手机号），但必须 PNG、不耐压缩。\n\n**抗压缩模式：最多 11 位**，可抗 JPEG/缩放/裁剪/噪声/模糊/灰度（约 7 位更稳妥）。")
            with gr.Row():
                with gr.Column():
                    n_img = gr.Image(type="pil", format="png",label="原图")
                    n_digits = gr.Textbox(label="纯数字（0-9）", lines=1)
                    n_robust = gr.Checkbox(label="抗压缩优先（11位，可转JPEG）", value=False)
                    n_btn = gr.Button("嵌入数字", variant="primary")
                with gr.Column():
                    n_out = gr.Image(type="pil", format="png",label="含水印图（存PNG）")
                    n_msg = gr.Textbox(label="状态", interactive=False)
            n_btn.click(n_embed, [n_img, n_digits, n_robust], [n_out, n_msg])
            with gr.Row():
                nx_img = gr.Image(type="pil", format="png",label="检测图片")
                nx_robust = gr.Checkbox(label="该图是用「抗压缩」模式嵌入的", value=False)
                nx_btn = gr.Button("提取数字", variant="primary")
                nx_out = gr.Textbox(label="提取结果", interactive=False)
            nx_btn.click(n_extract, [nx_img, nx_robust], [nx_out])

        with gr.Tab("④ 模式B · 大容量中文(仅PNG)"):
            with gr.Row():
                with gr.Column():
                    b_img = gr.Image(type="pil", format="png",label="原图（建议较大）")
                    cap = gr.Textbox(label="容量", interactive=False)
                    b_img.change(b_capacity, [b_img], [cap])
                    b_text = gr.Textbox(label="中文文本", lines=5)
                    b_btn = gr.Button("嵌入", variant="primary")
                with gr.Column():
                    b_out = gr.Image(type="pil", format="png",label="含水印图（必须存PNG）")
                    b_msg = gr.Textbox(label="状态", interactive=False)
            b_btn.click(b_embed, [b_img, b_text], [b_out, b_msg])
            with gr.Row():
                bx_img = gr.Image(type="pil", format="png",label="检测图片")
                bx_btn = gr.Button("提取", variant="primary")
                bx_out = gr.Textbox(label="提取结果", lines=5, interactive=False)
            bx_btn.click(b_extract, [bx_img], [bx_out])

        with gr.Tab("⑤ 去水印"):
            with gr.Row():
                with gr.Column():
                    r_img = gr.Image(type="pil", format="png",label="含水印图片")
                    r_btn = gr.Button("去除TrustMark", variant="primary")
                with gr.Column():
                    r_out = gr.Image(type="pil", format="png",label="处理后")
                    r_msg = gr.Textbox(label="状态", interactive=False)
            r_btn.click(do_remove, [r_img], [r_out, r_msg])

        with gr.Tab("⑥ 本地中文库"):
            gr.Markdown(f"数据库文件：`{wc.DB_PATH}`（复制此文件即可迁移到其他机器）")
            with gr.Row():
                with gr.Column():
                    db_wid = gr.Textbox(label="ID（留空自动生成6位数字）")
                    db_text = gr.Textbox(label="中文内容", lines=3)
                    db_note = gr.Textbox(label="备注")
                    db_add = gr.Button("存入")
                    db_del = gr.Button("删除该ID")
                    db_status = gr.Textbox(label="状态", interactive=False)
                with gr.Column():
                    db_show = gr.Textbox(label="库内容", lines=15, interactive=False)
                    db_refresh = gr.Button("刷新列表")
            db_add.click(add_db, [db_wid, db_text, db_note], [db_status])
            db_del.click(del_db, [db_wid], [db_status])
            db_refresh.click(list_db, [], [db_show])
            demo.load(list_db, [], [db_show])

if __name__ == "__main__":
    import threading, webbrowser, time as _t
    def _open_browser():
        _t.sleep(12)  # 等模型加载完成再打开，避免打开时服务还没起来
        webbrowser.open("http://127.0.0.1:7860")
    threading.Thread(target=_open_browser, daemon=True).start()
    demo.launch(server_name="127.0.0.1", server_port=7860, share=False, inbrowser=False)
