"""生成模型客户端。"""

from langchain_deepseek import ChatDeepSeek

from app import config

llm = ChatDeepSeek(model=config.GENERATE_MODEL, temperature=config.TEMPERATURE)
