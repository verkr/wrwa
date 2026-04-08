# Telegram 消息监听与文件处理系统

## 功能说明

本程序能够：
1. **自动监听**指定的 Telegram 群组消息
2. **下载压缩包**文件（支持 zip、rar、tar、7z 等格式）
3. **智能提取密码** - 使用大模型从消息文本中自动提取压缩包密码
4. **解压文件**并使用提取的密码解密压缩包
5. **智能分析**文本内容，使用大模型提取符合关键词的信息
6. **保存结果**到本地 JSON 文件

## 安装依赖

```bash
pip install telethon aiofiles aiohttp rarfile py7zr
```

## 配置说明

### 方式一：环境变量推荐

```bash
export TELEGRAM_API_ID="your_api_id"
export TELEGRAM_API_HASH="your_api_hash"
export TELEGRAM_PHONE="your_phone_number"
export LLM_API_KEY="your_llm_api_key"
export LLM_API_URL="https://api.openai.com/v1/chat/completions"
export LLM_MODEL="gpt-3.5-turbo"
```

### 方式二：直接修改代码

编辑 `telegram_monitor.py` 文件中的 `Config` 类：

```python
class Config:
    API_ID = 12345678  # 替换为你的 API ID
    API_HASH = "your_api_hash_here"  # 替换为你的 API Hash
    PHONE_NUMBER = "+861234567890"  # 替换为你的手机号
    
    MONITORED_GROUPS = [
        "group_username_1",  # 群组用户名
        -1001234567890,      # 或者群组 ID
    ]
    
    KEYWORDS = [
        "重要",
        "关键", 
        "通知",
        "报告",
        "数据",
    ]
    
    LLM_API_KEY = "sk-xxx"  # 大模型 API Key
    USE_LLM_ANALYSIS = True  # 是否启用大模型分析
```

## 获取 Telegram API 凭证

1. 访问 https://my.telegram.org
2. 登录你的 Telegram 账号
3. 点击 "API development tools"
4. 创建一个新应用，获取 `API_ID` 和 `API_HASH`

## 运行程序

```bash
python telegram_monitor.py
```

首次运行时，程序会要求你输入手机号和验证码进行认证。认证信息会保存在会话文件中。

## 目录结构

程序运行后会创建以下目录：

```
./
├── downloads/          # 下载的压缩包文件
├── extracted/          # 解压后的文件
├── results/            # 分析结果 (JSON 格式)
└── telegram_monitor.session  # Telegram 会话文件
```

## 输出示例

当检测到包含关键词的内容时，会在控制台显示：

```
==================================================
分析结果:
文件：report.txt
来源群组：-1001234567890
使用密码：secret123
匹配关键词：['重要', '报告']
重要性评分：4/10

相关内容片段:
  - 这是一份重要的年度报告
  - 关键数据如下所示
  - 请各部门注意此通知
==================================================
```

同时会在 `results/` 目录下生成详细的 JSON 文件。

## 密码提取功能

程序会自动从群组消息文本中提取压缩包密码。支持的密码格式包括：

- "密码是 xxx" / "password: xxx" / "pwd: xxx"
- "解压码：xxx" / "extraction code: xxx"  
- "密钥：xxx" / "key: xxx"
- "压缩密码：xxx" / "zip password: xxx"
- 其他类似密码的字符串

**多密码支持**: 大模型会智能识别消息中所有可能的密码，并按可能性排序返回多个候选密码。程序会自动尝试每个密码，直到成功解压为止。

**密码提取流程**:
1. 当收到包含文本和附件的消息时，首先使用大模型分析文本
2. 大模型返回一个密码候选列表（JSON 数组格式）
3. 程序依次尝试每个密码进行解压
4. 一旦某个密码解压成功，立即停止尝试并处理文件
5. 如果所有密码都失败，则记录错误日志

示例消息:
```
文件已上传，密码是 SecretKey2024
备用密码：Backup123
如果不行试试 OldPass999
```

程序会提取 `["SecretKey2024", "Backup123", "OldPass999"]` 并依次尝试。

## 自定义配置

### 修改监听的群组

```python
MONITORED_GROUPS = [
    "channel_name",           # 频道用户名
    "@group_username",        # 带@的群组名
    -1001234567890,           # 群组聊天 ID
]
```

### 修改关键词列表

```python
KEYWORDS = [
    "你的关键词 1",
    "你的关键词 2",
    # 添加更多关键词
]
```

### 关闭大模型分析

如果不想使用大模型，可以设置：

```python
USE_LLM_ANALYSIS = False
```

程序将只使用简单的关键词过滤，并且不会尝试从消息中提取密码。

### 更换大模型提供商

支持任何兼容 OpenAI API 格式的服务：

```python
LLM_API_URL = "https://your-custom-llm-api.com/v1/chat/completions"
LLM_MODEL = "your-model-name"
```

## 注意事项

1. **隐私安全**: 请妥善保管 API 凭证和会话文件
2. **群组权限**: 确保你的账号有权限访问所监控的群组
3. **文件大小**: 大文件下载可能需要较长时间
4. **API 限制**: 注意 Telegram 和大模型的 API 调用频率限制
5. **存储空间**: 定期清理 downloads 和 extracted 目录
6. **密码准确性**: 大模型提取的密码可能不总是准确，如果解压失败，可以尝试手动指定密码

## 故障排除

### 无法连接群组
- 检查群组名称是否正确
- 确认账号已加入该群组
- 对于私有群组，需要使用聊天 ID 而非用户名

### 大模型 API 调用失败
- 检查 API Key 是否有效
- 确认网络连接正常
- 查看是否有额度限制

### 解压失败
- 确认已安装对应的解压库 (rarfile, py7zr)
- 某些加密压缩包可能需要正确的密码
- 检查消息文本中是否包含密码信息
- 如果密码提取失败，可以手动修改代码指定密码

### 密码提取不准确
- 确保消息文本中包含明确的密码提示词
- 可以尝试调整大模型的温度参数（temperature）
- 检查大模型 API 响应是否正常

## 许可证

MIT License
