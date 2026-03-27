import os
import json
from openai import OpenAI

# 假设环境变量中已经配置了 DEEPSEEK_API_KEY
# 虽然名字是 OpenAI，但其 SDK 可以方便地调用兼容 OpenAI 接口的 DeepSeek API

class DeepSeekExtractor:
    """Layer 3: LLM 提取引擎 - 封装 DeepSeek 接口以支持 Structured Output"""
    def __init__(self, api_key: str = None, base_url: str = 'https://api.deepseek.com/v1', model: str = 'deepseek-chat'):
        self.api_key = api_key or os.environ.get('DEEPSEEK_API_KEY')
        self.base_url = base_url
        self.model = model
        
        if not self.api_key:
            raise ValueError("DEEPSEEK_API_KEY environment variable is not set")
            
        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def extract_structured_data(self, system_prompt: str, user_content: str, response_format_schema: dict) -> dict:
        """
        调用 DeepSeek API 进行提取，由于 DeepSeek 目前原生不完全支持 instructor/Pydantic schema 输出绑定，
        我们要求它输出 JSON，并通过 response_format={"type": "json_object"} 大幅增加合法 JSON 生成概率
        （需确认模型是否支持，如果不报错最佳，如果报错则移除 response_format 依赖纯 Prompt 约束）
        """
        # 将 JSON schema 说明附加到提示词中
        schema_str = json.dumps(response_format_schema, indent=2, ensure_ascii=False)
        full_system_prompt = (
            f"{system_prompt}\n\n"
            f"!!! IMPORTANT: YOU MUST RETURN ONLY A VALID JSON OBJECT MATCHING EXACTLY THIS JSON SCHEMA !!!\n"
            f"Do not wrap inside markdown blocks. Just raw JSON.\n"
            f"SCHEMA:\n{schema_str}"
        )

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": full_system_prompt},
                    {"role": "user", "content": f"Extract data from this text:\n\n{user_content}"}
                ],
                response_format={"type": "json_object"},
                temperature=0.1 # 低温度降低幻觉
            )
            
            result_str = response.choices[0].message.content
            return json.loads(result_str)
        except Exception as e:
            # Fallback for models without json_object support
            if 'response_format' in str(e):
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": full_system_prompt},
                        {"role": "user", "content": f"Extract data from this text:\n\n{user_content}"}
                    ],
                    temperature=0.1
                )
                result_str = response.choices[0].message.content
                # 简单清理可能存在的 markdown json 标记
                result_str = result_str.replace('```json', '').replace('```', '').strip()
                return json.loads(result_str)
            else:
                raise e
