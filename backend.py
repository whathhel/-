from cozepy import Coze, TokenAuth, Message, MessageRole, MessageContentType, ChatEventType
import json
from dotenv import load_dotenv
import os
from flask import Flask, request, jsonify
from cozepy import Coze, TokenAuth

# 加载环境变量
load_dotenv()

# 从环境变量读取
COZE_API_TOKEN = os.getenv("COZE_API_TOKEN")
COZE_BOT_ID = os.getenv("COZE_BOT_ID")
COZE_BASE_URL = "https://api.coze.cn"

# 初始化 Flask 应用
app = Flask(__name__)

# 初始化 Coze 客户端 (全局单例)
coze = Coze(auth=TokenAuth(token=COZE_API_TOKEN), base_url=COZE_BASE_URL)

# 一个简单的字典用于存储每个用户的对话历史，生产环境应替换为 Redis 或数据库
# 结构: { "user_unique_id": {"conversation_id": "coze_conv_id", "history": []} }
user_sessions = {}


def get_or_create_conversation(user_id: str):
    """
    核心功能: 为每个用户获取或创建一个 Coze 会话 (Conversation)
    这个会话 ID 是实现上下文记忆的关键。
    """
    if user_id not in user_sessions:
        # 为这个新用户创建一个全新的 Coze 会话
        conversation = coze.conversations.create(bot_id=COZE_BOT_ID)
        user_sessions[user_id] = {
            "conversation_id": conversation.id,
            # 可以在这里额外存储一些历史摘要，但 Coze 的 Conversation 已经帮我们管理了消息历史
        }
        print(f"为用户 {user_id} 创建了新会话: {conversation.id}")
    return user_sessions[user_id]["conversation_id"]


@app.route('/chat', methods=['POST'])
def chat():
    """
    与前端 Android App 交互的主要接口。
    期望接收 JSON: {"user_id": "your_app_user_id", "message": "你好，智能体！"}
    """
    data = request.get_json()

    # 1. 验证请求参数
    if not data or 'user_id' not in data or 'message' not in data:
        return jsonify({"error": "请求体必须包含 'user_id' 和 'message' 字段"}), 400

    user_id = data['user_id']
    user_message = data['message']

    # 2. 获取或创建对话上下文 (实现功能点2)
    conversation_id = get_or_create_conversation(user_id)

    try:
        chat_poll = coze.chat.create_and_poll(
            bot_id=COZE_BOT_ID,
            conversation_id=conversation_id,
            user_id=user_id,
            additional_messages=[
                Message.build_user_question_text(user_message)
            ],
        )

        # 修改这段：解析 JSON 格式的回复
        assistant_reply = "抱歉，我没有获取到有效的回复。"
        if chat_poll.chat.status == 'completed':
            for message in chat_poll.messages:
                if message.role == MessageRole.ASSISTANT:
                    raw_content = message.content
                    # 如果返回的是 JSON，提取 normal_output
                    try:
                        if raw_content.strip().startswith('{'):
                            data = json.loads(raw_content)
                            assistant_reply = data.get('normal_output', raw_content)
                        else:
                            assistant_reply = raw_content
                    except:
                        assistant_reply = raw_content
                    break
        else:
            print(f"对话失败，状态: {chat_poll.chat.status}")
            return jsonify({"error": f"智能体处理失败"}), 500

        return jsonify({
            "success": True,
            "reply": assistant_reply,  # 现在是纯文本了
            "conversation_id": conversation_id
        })

    except Exception as e:
        print(f"调用 Coze API 时发生错误: {e}")
        return jsonify({"error": "后端服务内部错误"}), 500


# 可选: 添加一个健康检查接口
@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({"status": "ok"})


if __name__ == '__main__':
    # 启动 Flask 开发服务器
    # 注意: 这只是开发服务器，生产环境应使用 gunicorn 或 uwsgi
    app.run(host='0.0.0.0', port=5000, debug=True)