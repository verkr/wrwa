#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Telegram 消息监听与文件处理系统
功能：
1. 监听指定群组的消息
2. 自动下载压缩包文件
3. 使用大模型从消息文本中智能提取压缩包密码（支持多个候选密码）
4. 自动尝试多个密码解压压缩包
5. 使用大模型分析文本内容并提取符合关键词的信息
"""

import os
import asyncio
import zipfile
import tarfile
import rarfile
import shutil
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime

from telethon import TelegramClient, events
from telethon.tl.types import Message, DocumentAttributeFilename
import aiofiles
import aiohttp

# ==================== 配置部分 ====================
class Config:
    # Telegram API 配置 (从 https://my.telegram.org 获取)
    API_ID = int(os.getenv("TELEGRAM_API_ID", "YOUR_API_ID"))
    API_HASH = os.getenv("TELEGRAM_API_HASH", "YOUR_API_HASH")
    PHONE_NUMBER = os.getenv("TELEGRAM_PHONE", "YOUR_PHONE_NUMBER")
    
    # 会话名称
    SESSION_NAME = "telegram_monitor"
    
    # 要监听的群组列表 (可以是群组用户名或聊天ID)
    MONITORED_GROUPS = [
        "group_username_1",
        "group_username_2",
        # 或者使用聊天ID: -1001234567890
    ]
    
    # 文件下载目录
    DOWNLOAD_DIR = Path("./downloads")
    EXTRACT_DIR = Path("./extracted")
    
    # 支持的压缩文件格式
    SUPPORTED_EXTENSIONS = ['.zip', '.rar', '.tar', '.tar.gz', '.tgz', '.7z']
    
    # 文本文件扩展名
    TEXT_EXTENSIONS = ['.txt', '.md', '.log', '.csv', '.json', '.xml', '.html']
    
    # 关键词列表 (用于过滤内容)
    KEYWORDS = [
        "重要",
        "关键",
        "通知",
        "报告",
        "数据",
        # 添加更多关键词
    ]
    
    # 大模型 API 配置
    LLM_API_KEY = os.getenv("LLM_API_KEY", "YOUR_LLM_API_KEY")
    LLM_API_URL = os.getenv("LLM_API_URL", "https://api.openai.com/v1/chat/completions")
    LLM_MODEL = os.getenv("LLM_MODEL", "gpt-3.5-turbo")
    
    # 是否使用大模型进行内容分析
    USE_LLM_ANALYSIS = True


# ==================== 日志工具 ====================
class Logger:
    @staticmethod
    def info(message: str):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [INFO] {message}")
    
    @staticmethod
    def error(message: str):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [ERROR] {message}")
    
    @staticmethod
    def success(message: str):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [SUCCESS] {message}")


# ==================== 文件处理器 ====================
class FileProcessor:
    def __init__(self, download_dir: Path, extract_dir: Path):
        self.download_dir = download_dir
        self.extract_dir = extract_dir
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.extract_dir.mkdir(parents=True, exist_ok=True)
    
    async def download_file(self, message: Message, client: TelegramClient) -> Optional[Path]:
        """下载消息中的文件"""
        if not message.media or not hasattr(message.media, 'document'):
            return None
        
        document = message.media.document
        file_name = None
        
        # 获取文件名
        for attr in document.attributes:
            if isinstance(attr, DocumentAttributeFilename):
                file_name = attr.file_name
                break
        
        if not file_name:
            file_name = f"file_{message.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # 检查是否为支持的压缩格式
        file_ext = Path(file_name).suffix.lower()
        if file_ext not in Config.SUPPORTED_EXTENSIONS:
            return None
        
        download_path = self.download_dir / file_name
        
        try:
            Logger.info(f"开始下载文件: {file_name}")
            await client.download_media(message, file=str(download_path))
            Logger.success(f"文件下载完成: {download_path}")
            return download_path
        except Exception as e:
            Logger.error(f"下载文件失败: {e}")
            return None
    
    def extract_archive(self, archive_path: Path, password: Optional[str] = None) -> Optional[Path]:
        """解压压缩文件"""
        try:
            file_ext = archive_path.suffix.lower()
            extract_to = self.extract_dir / archive_path.stem
            
            Logger.info(f"开始解压：{archive_path}" + (f" (使用密码)" if password else ""))
            
            if file_ext == '.zip':
                with zipfile.ZipFile(archive_path, 'r') as zip_ref:
                    # 检查是否需要密码
                    if password:
                        zip_ref.setpassword(password.encode('utf-8'))
                    zip_ref.extractall(extract_to)
            elif file_ext == '.rar':
                with rarfile.RarFile(archive_path, 'r') as rar_ref:
                    if password:
                        rar_ref.setpassword(password)
                    rar_ref.extractall(extract_to)
            elif file_ext in ['.tar', '.tar.gz', '.tgz']:
                mode = 'r:gz' if file_ext in ['.tar.gz', '.tgz'] else 'r'
                with tarfile.open(archive_path, mode) as tar_ref:
                    tar_ref.extractall(extract_to)
            elif file_ext == '.7z':
                # 需要安装 py7zr 库
                import py7zr
                with py7zr.SevenZipFile(archive_path, mode='r', password=password) as z7_ref:
                    z7_ref.extractall(extract_to)
            else:
                Logger.error(f"不支持的压缩格式：{file_ext}")
                return None
            
            Logger.success(f"解压完成：{extract_to}")
            return extract_to
            
        except Exception as e:
            Logger.error(f"解压失败：{e}")
            return None
    
    def find_text_files(self, directory: Path) -> List[Path]:
        """递归查找所有文本文件"""
        text_files = []
        
        for root, dirs, files in os.walk(directory):
            for file in files:
                file_path = Path(root) / file
                if file_path.suffix.lower() in Config.TEXT_EXTENSIONS:
                    text_files.append(file_path)
        
        return text_files
    
    async def read_file_content(self, file_path: Path) -> Optional[str]:
        """读取文件内容"""
        try:
            async with aiofiles.open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = await f.read()
                return content
        except Exception as e:
            Logger.error(f"读取文件 {file_path} 失败: {e}")
            return None


# ==================== 大模型分析器 ====================
class LLMAnalyzer:
    def __init__(self, api_key: str, api_url: str, model: str):
        self.api_key = api_key
        self.api_url = api_url
        self.model = model
    
    async def extract_password(self, message_text: str) -> List[str]:
        """使用大模型从消息文本中提取压缩包密码（可能返回多个候选密码）"""
        
        prompt = f"""
请分析以下消息文本，提取其中所有可能作为压缩包密码的信息。

消息文本：
{message_text}

任务要求：
1. 识别文本中所有可能作为密码的内容（通常是字母数字组合、特殊字符串等）
2. 密码可能出现在以下语境中：
   - "密码是 xxx" / "password: xxx" / "pwd: xxx"
   - "解压码：xxx" / "extraction code: xxx"
   - "密钥：xxx" / "key: xxx"
   - "压缩密码：xxx" / "zip password: xxx"
   - 或者任何看起来像密码的字符串（连续的字母数字组合、特殊格式字符串等）
3. 按可能性从高到低排序，返回所有可能的密码候选
4. 直接返回 JSON 数组格式，例如：["password1", "password2", "password3"]
5. 如果没有找到任何可能的密码，返回空数组 []

请直接返回 JSON 数组，不要包含任何解释或额外文字。
"""
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "你是一个专业的信息提取助手，擅长从文本中识别和提取密码信息。请返回 JSON 数组格式的密码列表。"},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1,
            "max_tokens": 200
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(self.api_url, headers=headers, json=payload) as response:
                    if response.status == 200:
                        result = await response.json()
                        content = result['choices'][0]['message']['content'].strip()
                        
                        # 解析 JSON 数组
                        import re
                        import json
                        
                        # 尝试提取 JSON 数组
                        json_match = re.search(r'\[.*?\]', content, re.DOTALL)
                        if json_match:
                            passwords = json.loads(json_match.group())
                            if isinstance(passwords, list):
                                Logger.info(f"LLM 提取到 {len(passwords)} 个候选密码")
                                return passwords
                        
                        # 如果不是 JSON 格式，尝试从文本中提取可能的密码
                        # 查找常见的密码模式
                        password_patterns = [
                            r'(?:密码|password|pwd|key|code|解压码 | 密钥)[:：\s]*["\']?([a-zA-Z0-9_@#$%^&*!.-]{4,32})["\']?',
                            r'["\']([a-zA-Z0-9_@#$%^&*!.-]{8,20})["\']',
                            r'\b([a-zA-Z0-9]{8,20})\b'
                        ]
                        
                        found_passwords = []
                        for pattern in password_patterns:
                            matches = re.findall(pattern, content, re.IGNORECASE)
                            found_passwords.extend(matches)
                        
                        # 去重并返回
                        unique_passwords = list(dict.fromkeys(found_passwords))
                        if unique_passwords:
                            Logger.info(f"从响应中提取到 {len(unique_passwords)} 个候选密码")
                            return unique_passwords
                        
                        return []
                    else:
                        Logger.error(f"LLM API 请求失败：{response.status}")
                        return []
                        
        except Exception as e:
            Logger.error(f"提取密码失败：{e}")
            return []
    
    async def try_extract_with_multiple_passwords(self, archive_path: Path, passwords: List[str]) -> Optional[Path]:
        """尝试使用多个密码解压文件"""
        if not passwords:
            Logger.info("没有可用的密码，尝试无密码解压")
            return self.file_processor.extract_archive(archive_path, password=None)
        
        for i, password in enumerate(passwords, 1):
            Logger.info(f"尝试密码 {i}/{len(passwords)}: {password[:3]}***")
            extracted_dir = self.file_processor.extract_archive(archive_path, password=password)
            if extracted_dir:
                Logger.success(f"使用密码 '{password}' 解压成功!")
                return extracted_dir
        
        Logger.error(f"所有 {len(passwords)} 个密码都尝试失败")
        return None
    
    async def analyze_content(self, text: str, keywords: List[str]) -> Dict[str, Any]:
        """使用大模型分析文本内容，提取符合关键词的信息"""
        
        prompt = f"""
请分析以下文本内容，提取与以下关键词相关的重要信息：

关键词列表：{', '.join(keywords)}

文本内容：
{text[:3000]}  # 限制长度避免超出 token 限制

请以 JSON 格式返回结果，包含以下字段：
- relevant_sections: 包含关键词的相关段落列表
- summary: 内容摘要
- importance_score: 重要性评分 (1-10)
- extracted_keywords: 实际匹配到的关键词

如果没有找到相关内容，请返回空的结果。
"""
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "你是一个专业的文本分析助手，擅长从大量文本中提取关键信息。"},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.3,
            "max_tokens": 1500
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(self.api_url, headers=headers, json=payload) as response:
                    if response.status == 200:
                        result = await response.json()
                        content = result['choices'][0]['message']['content']
                        
                        # 尝试解析 JSON 响应
                        import json
                        import re
                        json_match = re.search(r'\{.*\}', content, re.DOTALL)
                        if json_match:
                            return json.loads(json_match.group())
                        else:
                            return {"raw_response": content}
                    else:
                        Logger.error(f"LLM API 请求失败: {response.status}")
                        return {"error": f"API Error: {response.status}"}
                        
        except Exception as e:
            Logger.error(f"LLM 分析失败: {e}")
            return {"error": str(e)}
    
    def simple_keyword_filter(self, text: str, keywords: List[str]) -> Dict[str, Any]:
        """简单的关键词过滤（不使用大模型时的备选方案）"""
        found_keywords = []
        relevant_sections = []
        
        lines = text.split('\n')
        for line in lines:
            for keyword in keywords:
                if keyword in line:
                    if keyword not in found_keywords:
                        found_keywords.append(keyword)
                    relevant_sections.append(line.strip())
        
        return {
            "relevant_sections": relevant_sections[:20],  # 限制返回数量
            "summary": f"找到 {len(relevant_sections)} 条包含关键词的内容",
            "importance_score": min(10, len(found_keywords) * 2),
            "extracted_keywords": found_keywords
        }


# ==================== Telegram 监听器 ====================
class TelegramMonitor:
    def __init__(self):
        self.client = TelegramClient(
            Config.SESSION_NAME,
            Config.API_ID,
            Config.API_HASH
        )
        self.file_processor = FileProcessor(Config.DOWNLOAD_DIR, Config.EXTRACT_DIR)
        
        if Config.USE_LLM_ANALYSIS:
            self.llm_analyzer = LLMAnalyzer(
                Config.LLM_API_KEY,
                Config.LLM_API_URL,
                Config.LLM_MODEL
            )
        else:
            self.llm_analyzer = None
    
    async def start(self):
        """启动监听器"""
        Logger.info("正在连接 Telegram...")
        await self.client.start(phone=Config.PHONE_NUMBER)
        Logger.success("已成功连接到 Telegram")
        
        # 获取要监听的群组实体
        group_entities = []
        for group in Config.MONITORED_GROUPS:
            try:
                entity = await self.client.get_entity(group)
                group_entities.append(entity)
                Logger.success(f"已找到群组: {group}")
            except Exception as e:
                Logger.error(f"无法访问群组 {group}: {e}")
        
        if not group_entities:
            Logger.error("没有可监听的群组，程序退出")
            return
        
        # 注册事件处理器
        @self.client.on(events.NewMessage(chats=group_entities))
        async def handler(event):
            await self.process_message(event.message)
        
        Logger.info("开始监听群组消息...")
        await self.client.run_until_disconnected()
    
    async def process_message(self, message: Message):
        """处理收到的消息"""
        Logger.info(f"收到来自 {message.chat_id} 的消息")
        
        # 首先尝试从消息文本中提取密码（如果有文本的话）
        passwords = []
        if message.text and self.llm_analyzer:
            Logger.info("正在使用大模型从消息文本中提取密码...")
            passwords = await self.llm_analyzer.extract_password(message.text)
            if passwords:
                Logger.success(f"成功提取 {len(passwords)} 个候选密码：{passwords[:3]}{'...' if len(passwords) > 3 else ''}")
            else:
                Logger.info("未在消息文本中找到密码")
        
        # 检查是否有附件
        if message.media and hasattr(message.media, 'document'):
            downloaded_file = await self.file_processor.download_file(message, self.client)
            
            if downloaded_file:
                # 使用提取的多个密码尝试解压文件
                extracted_dir = await self.llm_analyzer.try_extract_with_multiple_passwords(downloaded_file, passwords)
                
                if extracted_dir:
                    # 查找并处理文本文件
                    text_files = self.file_processor.find_text_files(extracted_dir)
                    
                    for text_file in text_files:
                        content = await self.file_processor.read_file_content(text_file)
                        if content:
                            # 使用最后一个尝试的密码（即成功的密码）
                            used_password = passwords[-1] if passwords else None
                            await self.analyze_and_save(content, text_file.name, message.chat_id, password=used_password)
    

    async def analyze_and_save(self, content: str, filename: str, chat_id: int, password: Optional[str] = None):
        """分析内容并保存结果"""
        Logger.info(f"正在分析文件：{filename}")
        
        # 首先进行简单的关键词过滤
        if self.llm_analyzer:
            simple_result = self.llm_analyzer.simple_keyword_filter(content, Config.KEYWORDS)
        else:
            simple_result = LLMAnalyzer.simple_keyword_filter(LLMAnalyzer, content, Config.KEYWORDS)
        
        if not simple_result['relevant_sections']:
            Logger.info(f"文件 {filename} 未找到匹配的关键词，跳过")
            return
        
        # 如果启用了大模型，进行深度分析
        if self.llm_analyzer and Config.USE_LLM_ANALYSIS:
            llm_result = await self.llm_analyzer.analyze_content(content, Config.KEYWORDS)
            analysis_result = {
                "filename": filename,
                "chat_id": chat_id,
                "analysis_time": datetime.now().isoformat(),
                "password_used": password,
                "simple_filter": simple_result,
                "llm_analysis": llm_result,
                "full_content_preview": content[:500]
            }
        else:
            analysis_result = {
                "filename": filename,
                "chat_id": chat_id,
                "analysis_time": datetime.now().isoformat(),
                "password_used": password,
                "simple_filter": simple_result,
                "full_content_preview": content[:500]
            }
        
        # 保存分析结果
        await self.save_results(analysis_result)
    
    async def save_results(self, result: Dict[str, Any]):
        """保存分析结果到文件"""
        results_dir = Path("./results")
        results_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = results_dir / f"result_{timestamp}.json"
        
        import json
        async with aiofiles.open(output_file, 'w', encoding='utf-8') as f:
            await f.write(json.dumps(result, ensure_ascii=False, indent=2))
        
        Logger.success(f"分析结果已保存: {output_file}")
        
        # 同时打印到控制台
        print("\n" + "="*50)
        print("分析结果:")
        print(f"文件: {result['filename']}")
        print(f"来源群组: {result['chat_id']}")
        print(f"匹配关键词: {result['simple_filter']['extracted_keywords']}")
        print(f"重要性评分: {result['simple_filter']['importance_score']}/10")
        print("\n相关内容片段:")
        for section in result['simple_filter']['relevant_sections'][:5]:
            print(f"  - {section}")
        print("="*50 + "\n")
    

# ==================== 主程序入口 ====================
async def main():
    """主函数"""
    Logger.info("=" * 60)
    Logger.info("Telegram 消息监听与文件处理系统")
    Logger.info("=" * 60)
    
    # 检查配置
    if Config.API_ID == "YOUR_API_ID" or Config.API_HASH == "YOUR_API_HASH":
        Logger.error("请先配置 Telegram API 凭证!")
        Logger.error("请在 https://my.telegram.org 获取 API_ID 和 API_HASH")
        Logger.error("然后设置环境变量或在代码中直接配置")
        return
    
    if not Config.MONITORED_GROUPS:
        Logger.error("请配置要监听的群组列表!")
        return
    
    # 创建并启动监听器
    monitor = TelegramMonitor()
    await monitor.start()


if __name__ == "__main__":
    # 安装必要的依赖
    # pip install telethon aiofiles aiohttp rarfile py7zr
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        Logger.info("程序已手动停止")
    except Exception as e:
        Logger.error(f"程序运行出错: {e}")
