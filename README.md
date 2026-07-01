# 📄 DeWatermark

> 本项目基于 [StuHude/PDF-Watermark-Removal](https://github.com/StuHude/PDF-Watermark-Removal?tab=readme-ov-file) 开发，感谢原作者的出色工作！
>
> This project is built upon [StuHude/PDF-Watermark-Removal](https://github.com/StuHude/PDF-Watermark-Removal?tab=readme-ov-file). Many thanks to the original author!

---

## 简介 / Introduction

针对 PDF 论文（特别是 **papers.ssrn.com** 下载的论文）中的**浅灰色水印**以及**每行开头的数字编号**进行处理，方便翻译软件划词翻译。

A tool to remove **light gray watermarks** and **line numbers** from academic PDF papers (especially those from **papers.ssrn.com**), making them easier for translation tools to process.

### 能去掉的水印 / Supported Watermarks

- ✅ **papers.ssrn.com 论文的浅灰色水印** — 经过针对性优化
- ✅ 其他 PDF 的**浅灰色半透明水印**（RGB ≥ 160）— 如 "草稿"、"DRAFT"、"CONFIDENTIAL" 等
- ✅ **灰色背景水印**、浮水印
- ❌ 深色水印、彩色水印、嵌入图片中的水印 **不能处理**

### 功能特性 / Features

-  将 PDF 渲染为图片后去除水印，再拼回 PDF
-  **保留原始文字层**（可选中复制）
-  **可选去除行号**（每行开头的数字编号）
-  **多文件批量处理**
-  **实时预览处理结果**
-  **可中断处理**

---

## 效果展示 / Effect Demo

> 以下展示处理前后的对比效果。左侧为原始 PDF，选中文字时会连带行号和水印一起选中；右侧为处理后的 PDF，行号和水印已被去除，文字可正常选中。
>
> Before and after comparison. The original PDF (left) selects line numbers and watermarks together with the text; after processing (right), line numbers and watermarks are removed, and text can be selected cleanly.

| 处理前 Before | 处理后 After |
| :---: | :---: |
| ![before](before%20processing.png) | ![after](after%20processing.png) |
| 选中文字时行号 + 水印一并选中 | 行号和水印已去除，文字正常选中 |

---

## 使用方法 / Usage

### 方式一：直接运行 exe

下载 `dist/app.exe`，双击运行，浏览器会自动打开。

> 首次运行 Windows 可能弹出安全提示，点击「仍要运行」即可。

### 方式二：源码运行（开发者）

本项目使用 **Python 3.12** 开发，其他 Python 版本可自行尝试（未充分测试）。

```bash
# 安装依赖
pip install flask pymupdf Pillow numpy

# 直接启动（index.html 在项目根目录，无需额外配置）
python app.py
```

浏览器访问 `http://127.0.0.1:5000`

### 操作步骤

1. 点击 **「📁 选择 PDF 文件」** — 使用系统原生对话框选择文件
2. 可选：勾选 **「去除行号」** — 删除每行开头的数字
3. 点击 **「▶ 开始处理」**
4. 等待处理完成，右侧预览区可查看效果
5. 输出文件保存在**源文件所在目录**（单文件）或 `output/` 子目录（多文件）

---

## 项目结构 / Project Structure

```
text
DeWatermark/
├── app.py              ← 主程序（含自动安装依赖）
├── index.html          ← Web UI
├── requirements.txt    ← 依赖清单
├── README.md           ← 说明文档
├── LICENSE
├── before processing.png
└── after processing.png
```

首次运行 `app.py` 会自动检测并安装缺失的依赖，无需手动执行 `pip install`。

---

## 关于本项目 / About

本项目使用 **DeepSeek-v4-flash** 模型在原项目基础上进行修改和完善。本人技术能力有限，当前版本做的很粗糙，代码结构和 UI 设计还有很多不足之处，恳请大家谅解。

欢迎各位开发者继续改进本项目。如果有任何建议或想法，也欢迎提出！

This project was modified and enhanced based on the original work using the **DeepSeek-v4-flash** model. My technical skills are limited. I apologize for any inconvenience and appreciate your understanding.

Contributions are welcome! Feel free to submit Issues or Pull Requests. If you have any suggestions or ideas, please don't hesitate to share.

---

## 免责声明 / Disclaimer

本工具**只用作学习交流**，请勿用于商业或侵权用途。

This tool is **for learning and communication purposes only**. Do not use it for commercial or infringing purposes.

---

## 致谢 / Credits

- [StuHude/PDF-Watermark-Removal](https://github.com/StuHude/PDF-Watermark-Removal?tab=readme-ov-file) — 原始项目 / Original project
- [DeepSeek](https://deepseek.com/) — AI 辅助修改 / AI-assisted modifications
- [PyMuPDF](https://github.com/pymupdf/PyMuPDF) — PDF 处理 / PDF processing
- [Pillow](https://python-pillow.org/) — 图像处理 / Image processing
- [Flask](https://flask.palletsprojects.com/) — Web 框架 / Web framework
