import os
import fitz  # PyMuPDF
from typing import List, Dict, Any

class DocumentParser:
    """Layer 1: 文档解析层 - 使用 PyMuPDF 进行快速本地解析和分类"""
    
    def __init__(self):
        pass

    def _classify_page(self, page: fitz.Page) -> str:
        """快速判断页面内容类型，决定后续处理复杂度"""
        # 宽x高 大于 50000 算大图
        has_large_images = False
        for img in page.get_images():
            if img[2] * img[3] > 50000:
                has_large_images = True
                break
                
        # 判断文本密度
        text = page.get_text()
        text_ratio = len(text) / max(page.rect.width * page.rect.height, 1)

        if has_large_images or (text_ratio < 0.005 and len(text) > 0):
            # 简化起见，当前端到端示例中，复杂页依然提取可用文本 + 标记
            return "complex"
        elif len(page.find_tables().tables) > 0:
            return "table"
        else:
            return "text"

    def parse_pdf(self, file_path: str) -> List[Dict[str, Any]]:
        """解析 PDF 并将页面转换为带元数据的文本字典列表"""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"PDF file not found: {file_path}")

        doc = fitz.open(file_path)
        pages_content = []

        for page_num in range(len(doc)):
            page = doc[page_num]
            page_type = self._classify_page(page)
            
            # 使用 get_text("text") 作为通用提取方式
            # 在高级版本中，这里可以接入 Docling 或 Gemini Vision 进行混合读取
            text = page.get_text("text")
            
            # 简单清洗
            cleaned_text = "\n".join([line.strip() for line in text.split('\n') if line.strip()])
            
            pages_content.append({
                "page_num": page_num + 1,
                "page_type": page_type,
                "content": cleaned_text,
                "file_name": os.path.basename(file_path)
            })

        doc.close()
        return pages_content
