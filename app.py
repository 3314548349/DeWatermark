"""DeWatermark — PDF Watermark Removal Tool"""

import subprocess as _subprocess
import sys as _sys

_REQUIRED = [
    ('flask', 'flask>=3.0'),
    ('numpy', 'numpy>=1.24'),
    ('pymupdf', 'pymupdf>=1.23'),
    ('PIL', 'Pillow>=10.0'),
]

for _imp_name, _pkg in _REQUIRED:
    try:
        __import__(_imp_name)
    except ImportError:
        print(f"缺少依赖 {_pkg}，正在自动安装...")
        try:
            _subprocess.check_call(
                [_sys.executable, '-m', 'pip', 'install', '--quiet', _pkg],
                timeout=120)
            print(f"{_pkg} 安装成功")
        except Exception as _e:
            print(f"自动安装失败: {_e}")
            print(f"请手动运行: pip install {_pkg}")
            _sys.exit(1)

import importlib as _importlib
_importlib.invalidate_caches()

# ── 正常导入 ──
from flask import Flask, render_template, request, send_file, jsonify
import os
import sys
import re
import numpy as np
import pymupdf as fitz
from PIL import Image
import webbrowser
import threading
import time
import uuid
import shutil
from datetime import datetime

CONVERT_DPI = 300

# ── PyInstaller 路径适配 ──
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.join(os.environ.get('TEMP', os.path.expanduser('~')), 'pdfwm')
    TEMPLATE_DIR = sys._MEIPASS  # index.html 在 exe 解压根目录
    app = Flask(__name__, template_folder=TEMPLATE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    app = Flask(__name__, template_folder='.')

UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads')
PREVIEW_DIR = os.path.join(BASE_DIR, 'temp_preview')
WORK_DIR = os.path.join(BASE_DIR, 'temp_work')

# ── 任务进度跟踪 ──
tasks: dict[str, dict] = {}
_lock = threading.Lock()


# ═══════════════════════════════════════════════════════════════
#  核心：水印去除（与原逻辑一致）
# ═══════════════════════════════════════════════════════════════

def images_to_pdf(image_paths, output_path):
    pdf_doc = fitz.open()
    for image_path in image_paths:
        with Image.open(image_path) as img:
            img_width, img_height = img.size
        page_width = img_width * 72 / CONVERT_DPI
        page_height = img_height * 72 / CONVERT_DPI
        page = pdf_doc.new_page(width=page_width, height=page_height)
        page.insert_image(page.rect, filename=image_path)
    pdf_doc.save(output_path, deflate=True)
    pdf_doc.close()


# ── 行号识别与擦除 ──

def _is_line_number(span, line_bbox):
    text = span.get("text", "").strip()
    if not text:
        return False
    bbox = span.get("bbox", (0, 0, 0, 0))
    if bbox[0] - line_bbox[0] > 6:
        return False
    if not re.match(r'^\d+[\.,\)\]\}\-\:]?\s*$', text):
        return False
    digits = re.sub(r'\D', '', text)
    if len(digits) > 4:
        return False
    return True


def _erase_line_numbers_from_images(image_paths, original_pdf_path):
    doc = fitz.open(original_pdf_path)
    zoom = CONVERT_DPI / 72
    for page_num in range(min(len(image_paths), len(doc))):
        page = doc[page_num]
        blocks = page.get_text("dict").get("blocks", [])
        rects = []
        for block in blocks:
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                line_bbox = line.get("bbox", (0, 0, 0, 0))
                for span in line.get("spans", []):
                    if _is_line_number(span, line_bbox):
                        rects.append(span["bbox"])
        if not rects:
            continue
        pil_img = Image.open(image_paths[page_num])
        img = np.array(pil_img)
        h, w = img.shape[:2]
        for bbox in rects:
            x0 = max(0, int(bbox[0] * zoom) - 6)
            y0 = max(0, int(bbox[1] * zoom) - 2)
            x1 = min(w - 1, int(bbox[2] * zoom) + 4)
            y1 = min(h - 1, int(bbox[3] * zoom) + 3)
            if x1 > x0 and y1 > y0:
                img[y0:y1, x0:x1] = [255, 255, 255]
        Image.fromarray(img).save(image_paths[page_num])
    doc.close()


# ── 不可见文字覆盖层 ──

WATERMARK_COLOR_THRESHOLD = 160 / 255
_BASE_FONTS = {
    "courier": "Courier",
    "times": "Times-Roman",
    "helvetica": "Helvetica",
}


def _map_font(name):
    n = name.lower()
    prefix = "Helvetica"
    for key, val in _BASE_FONTS.items():
        if key in n:
            prefix = val
            break
    bold = "bold" in n
    italic = "italic" in n or "oblique" in n
    if bold and italic:
        return prefix + ("-BoldOblique" if prefix == "Courier" else "-BoldItalic")
    if bold:
        return prefix + "-Bold"
    if italic:
        return prefix + ("-Oblique" if prefix == "Courier" else "-Italic")
    return prefix


def _cjk_font_path():
    candidates = [
        "C:/Windows/Fonts/simsun.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simkai.ttf",
        "C:/Windows/Fonts/SIMSUN.TTC",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


_CJK_FONT = _cjk_font_path()


def _is_watermark_span(span):
    color = span.get("color")
    if color is None:
        return False
    if isinstance(color, (int, float)):
        return color >= WATERMARK_COLOR_THRESHOLD
    if isinstance(color, (tuple, list)) and len(color) >= 3:
        return all(c >= WATERMARK_COLOR_THRESHOLD for c in color[:3])
    return False


def add_invisible_text_layer(pdf_path, original_pdf_path, remove_line_numbers=False):
    doc = fitz.open(pdf_path)
    orig_doc = fitz.open(original_pdf_path)
    for page_num in range(min(len(doc), len(orig_doc))):
        page = doc[page_num]
        blocks = orig_doc[page_num].get_text("dict").get("blocks", [])
        for block in blocks:
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                line_bbox = line.get("bbox", (0, 0, 0, 0))
                for span in line.get("spans", []):
                    text = span.get("text", "").strip()
                    if not text:
                        continue
                    if _is_watermark_span(span):
                        continue
                    if remove_line_numbers and _is_line_number(span, line_bbox):
                        continue
                    bbox = span.get("bbox", (0, 0, 0, 0))
                    font_size = span.get("size", 12)
                    font_name = _map_font(span.get("font", ""))
                    has_cjk = any("一" <= ch <= "鿿" or "　" <= ch <= "〿"
                                  for ch in text)
                    try:
                        if has_cjk and _CJK_FONT:
                            page.insert_text(
                                point=(bbox[0], bbox[3]),
                                text=text,
                                fontname=font_name,
                                fontfile=_CJK_FONT,
                                fontsize=font_size,
                                render_mode=3,
                                color=(0, 0, 0),
                            )
                        else:
                            page.insert_text(
                                point=(bbox[0], bbox[3]),
                                text=text,
                                fontname=font_name,
                                fontsize=font_size,
                                render_mode=3,
                                color=(0, 0, 0),
                            )
                    except Exception:
                        pass
    tmp = pdf_path + ".tmp"
    doc.save(tmp, deflate=True, clean=True)
    doc.close()
    orig_doc.close()
    os.replace(tmp, pdf_path)


# ── 输出路径策略 ──

def _output_path(name: str, out_dir: str) -> str:
    """在给定的输出目录中生成输出文件名"""
    base, _ = os.path.splitext(name)
    return os.path.join(out_dir, f"{base}_output.pdf")


# ═══════════════════════════════════════════════════════════════
#  路由
# ═══════════════════════════════════════════════════════════════

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_files():
    """接收用户上传的一个或多个 PDF 文件"""
    files = request.files.getlist('files')
    saved = []
    for f in files:
        if f.filename and f.filename.lower().endswith('.pdf'):
            safe_name = os.path.basename(f.filename)
            dest = os.path.join(UPLOAD_DIR, safe_name)
            os.makedirs(UPLOAD_DIR, exist_ok=True)
            f.save(dest)
            saved.append({'name': safe_name, 'path': dest})
    return jsonify({'files': saved})


@app.route('/pick_files', methods=['POST'])
def pick_files():
    """用系统原生对话框选择文件，返回完整路径"""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes('-topmost', True)
        files = filedialog.askopenfilenames(
            title="选择 PDF 文件（可多选）",
            filetypes=[("PDF 文件", "*.pdf")]
        )
        root.destroy()
    except Exception as e:
        return jsonify({'error': f'无法打开文件对话框: {e}'}), 500

    if not files:
        return jsonify({'files': []})

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    result = []
    for f in files:
        name = os.path.basename(f)
        dest = os.path.join(UPLOAD_DIR, name)
        try:
            shutil.copy2(f, dest)
        except Exception:
            continue
        result.append({
            'name': name,
            'original_dir': os.path.dirname(os.path.abspath(f)),
        })
    return jsonify({'files': result})


@app.route('/remove_watermark', methods=['POST'])
def start_processing():
    """启动后台处理任务，返回 task_id"""
    data = request.get_json() or {}
    file_infos = data.get('files', [])    # [{name, original_dir}]
    remove_line_numbers = data.get('remove_line_numbers', False)

    if not file_infos:
        return jsonify({'error': '没有选择文件'}), 400

    is_multi = len(file_infos) > 1
    task_id = uuid.uuid4().hex[:12]

    task = {
        'status': 'processing',
        'overall_progress': 0.0,
        'current_file': '',
        'file_progress': 0.0,
        'current_page': 0,
        'is_multi': is_multi,
        'results': [],
        'preview_dir': '',
        'total_files': len(file_infos),
        'completed_files': 0,
    }
    with _lock:
        tasks[task_id] = task

    thread = threading.Thread(
        target=_process_task,
        args=(task_id, file_infos, remove_line_numbers, is_multi))
    thread.daemon = True
    thread.start()

    return jsonify({'task_id': task_id})


def _process_task(task_id, file_infos, remove_line_numbers, is_multi):
    task = tasks[task_id]
    preview_dir = os.path.join(PREVIEW_DIR, task_id)
    os.makedirs(preview_dir, exist_ok=True)
    task['preview_dir'] = preview_dir

    total_files = len(file_infos)

    # 多文件：统一输出到第一个文件所在目录的 output/ 下（只建一次）
    if is_multi:
        base_dir = file_infos[0]['original_dir']
        _out_dir = os.path.join(base_dir, "output")
        if os.path.exists(_out_dir):
            _out_dir = os.path.join(base_dir, f"output_{datetime.now():%Y%m%d_%H%M%S}")
        os.makedirs(_out_dir, exist_ok=True)
    else:
        _out_dir = None  # 单文件每份各自处理

    for fi, info in enumerate(file_infos):
        if task.get('cancel_requested'):
            break

        name = info['name']
        original_dir = info['original_dir']
        src = os.path.join(UPLOAD_DIR, name)

        if not os.path.exists(src):
            task['results'].append({
                'name': name, 'output_path': '', 'page_count': 0,
                'preview_prefix': '', 'preview_count': 0,
                'error': '文件未找到', 'done': True,
            })
            task['completed_files'] = fi + 1
            continue

        task['current_file'] = name
        task['file_progress'] = 0.0

        work_dir = os.path.join(WORK_DIR, task_id, f'f{fi}')
        os.makedirs(work_dir, exist_ok=True)

        out_path = None  # 提前定义，防止取消时 NameError

        try:
            # 1. PDF → 图片 + 去水印
            doc = fitz.open(src)
            zoom = CONVERT_DPI / 72
            total_pages = doc.page_count
            image_paths = []

            for pn in range(total_pages):
                if task.get('cancel_requested'):
                    doc.close(); raise InterruptedError('用户取消')
                page = doc[pn]
                pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
                ipath = os.path.join(work_dir, f"page_{pn+1}.png")
                pix.save(ipath)
                image_paths.append(ipath)
                # 去水印（PIL + numpy，无需 opencv）
                pil_img = Image.open(ipath)
                img = np.array(pil_img)
                mask = np.all(img >= 160, axis=2)
                img[mask] = [255, 255, 255]
                Image.fromarray(img).save(ipath)

                task['file_progress'] = round((pn + 1) / total_pages * 100, 1)
                task['current_page'] = pn + 1
                overall = (fi / total_files) * 100 + task['file_progress'] / total_files
                task['overall_progress'] = round(overall, 1)
            doc.close()

            # 2. 可选 擦除行号
            if remove_line_numbers:
                _erase_line_numbers_from_images(image_paths, src)

            # 3. 预览缩略图
            preview_images = []
            for pi, ipath in enumerate(image_paths):
                with Image.open(ipath) as pil:
                    ratio = 800 / pil.width
                    thumb = pil.resize((800, int(pil.height * ratio)), Image.LANCZOS)
                    tpath = os.path.join(preview_dir, f'p{fi}_{pi}.jpg')
                    thumb.save(tpath, 'JPEG', quality=85)
                    preview_images.append(tpath)

            # 4. 拼回 PDF
            out_dir = _out_dir if is_multi else original_dir
            out_path = _output_path(name, out_dir)
            images_to_pdf(image_paths, out_path)

            # 5. 文字层
            add_invisible_text_layer(out_path, src,
                                     remove_line_numbers=remove_line_numbers)

            task['results'].append({
                'name': name,
                'output_path': out_path,
                'page_count': total_pages,
                'preview_prefix': f'p{fi}',
                'preview_count': len(preview_images),
                'done': True,
            })

        except InterruptedError:
            if out_path and os.path.exists(out_path):
                os.remove(out_path)
            task['completed_files'] = fi + 1
            continue
        except Exception as e:
            task['results'].append({
                'name': name, 'output_path': '', 'page_count': 0,
                'preview_prefix': '', 'preview_count': 0,
                'error': str(e), 'done': True,
            })
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

        task['completed_files'] = fi + 1
        task['file_progress'] = 100.0
        overall = (fi + 1) / total_files * 100
        task['overall_progress'] = round(overall, 1)

    if task.get('cancel_requested'):
        task['status'] = 'cancelled'
    else:
        task['status'] = 'completed'
        task['overall_progress'] = 100.0


@app.route('/progress/<task_id>')
def get_progress(task_id):
    with _lock:
        task = tasks.get(task_id)
    if not task:
        return jsonify({'error': '任务不存在'}), 404
    return jsonify({
        'status': task['status'],
        'overall_progress': task['overall_progress'],
        'file_progress': task.get('file_progress', 0),
        'current_file': task['current_file'],
        'current_page': task.get('current_page', 0),
        'completed_files': task['completed_files'],
        'total_files': task['total_files'],
        'results': task['results'],   # 始终返回，以便渐进式展示
    })


@app.route('/cancel/<task_id>', methods=['POST'])
def cancel_task(task_id):
    """取消正在处理的任务"""
    with _lock:
        task = tasks.get(task_id)
        if task and task['status'] == 'processing':
            task['cancel_requested'] = True
            return jsonify({'ok': True})
    return jsonify({'ok': False}), 404


@app.route('/preview/<task_id>/<img_name>')
def preview_image(task_id, img_name):
    """提供预览缩略图"""
    safe = os.path.basename(img_name)
    path = os.path.join(PREVIEW_DIR, task_id, safe)
    if not os.path.exists(path):
        return '', 404
    return send_file(path, mimetype='image/jpeg')


@app.route('/download/<path:filepath>')
def download_file(filepath):
    """下载处理后的文件"""
    if not os.path.exists(filepath):
        return '', 404
    return send_file(filepath, as_attachment=True)


@app.route('/shutdown', methods=['POST'])
def shutdown():
    """关闭服务器，清理所有临时文件"""
    for d in (PREVIEW_DIR, WORK_DIR):
        if os.path.isdir(d):
            for item in os.listdir(d):
                p = os.path.join(d, item)
                try:
                    if os.path.isdir(p):
                        shutil.rmtree(p, ignore_errors=True)
                    else:
                        os.remove(p)
                except Exception:
                    pass
    os._exit(0)


# ── 心跳检测（浏览器关闭后自动退出）──
_last_beat = time.time()
_HEARTBEAT_TIMEOUT = 120  # 120 秒无心跳则退出


@app.route('/heartbeat')
def heartbeat():
    global _last_beat
    _last_beat = time.time()
    return 'ok'


def _heartbeat_watchdog():
    while True:
        time.sleep(30)
        if time.time() - _last_beat > _HEARTBEAT_TIMEOUT:
            os._exit(0)


# ═══════════════════════════════════════════════════════════════
#  启动
# ═══════════════════════════════════════════════════════════════

if __name__ == '__main__':
    # 清理上次残留的临时目录
    for d in (PREVIEW_DIR, WORK_DIR):
        if os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)

    # 确保目录存在
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    os.makedirs(WORK_DIR, exist_ok=True)

    # 自动打开浏览器
    threading.Timer(1.5, lambda: webbrowser.open('http://127.0.0.1:5000')).start()

    # 心跳看门狗（仅用于超时退出，不清理文件）
    threading.Thread(target=_heartbeat_watchdog, daemon=True).start()

    app.run(debug=False, port=5000, threaded=True)
