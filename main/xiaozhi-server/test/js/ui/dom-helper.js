// DOM元素
const connectButton = document.getElementById('connectButton');
const serverUrlInput = document.getElementById('serverUrl');
const connectionStatus = document.getElementById('connectionStatus');
const messageInput = document.getElementById('messageInput');
const sendTextButton = document.getElementById('sendTextButton');
const recordButton = document.getElementById('recordButton');
const stopButton = document.getElementById('stopButton');
// 会话记录（兼容旧版#conversation与新版#chatStream）
const conversationDiv = document.getElementById('conversation');
const chatStreamDiv = document.getElementById('chatStream');
const logContainer = document.getElementById('logContainer');
let visualizerCanvas = document.getElementById('audioVisualizer');

// ota 是否连接成功，修改成对应的样式
export function otaStatusStyle(flan) {
    if (flan) {
        document.getElementById('otaStatus').textContent = 'OTA已连接';
        document.getElementById('otaStatus').style.color = 'green';
    } else {
        document.getElementById('otaStatus').textContent = 'OTA未连接';
        document.getElementById('otaStatus').style.color = 'red';
    }
}

// ota 是否连接成功，修改成对应的样式
export function getLogContainer(flan) {
    return logContainer;
}

// 更新Opus库状态显示
export function updateScriptStatus(message, type) {
    const statusElement = document.getElementById('scriptStatus');
    if (statusElement) {
        statusElement.textContent = message;
        statusElement.className = `script-status ${type}`;
        statusElement.style.display = 'block';
        statusElement.style.width = 'auto';
    }
}

// 添加消息到会话记录
export function addMessage(text, isUser = false) {
    const normalizedText = (text || '').trim();
    if (!normalizedText) return;

    // 优先适配新版测试页 UI
    if (chatStreamDiv) {
        const lastMessage = chatStreamDiv.lastElementChild;
        const currentRoleClass = isUser ? 'user' : 'ai';
        if (
            lastMessage &&
            lastMessage.classList.contains('chat-message') &&
            lastMessage.classList.contains(currentRoleClass) &&
            ((lastMessage.textContent || '').trim() === normalizedText)
        ) {
            return;
        }

        const messageDiv = document.createElement('div');
        messageDiv.className = `chat-message ${isUser ? 'user' : 'ai'}`;
        messageDiv.innerHTML = `<div class="message-bubble">${normalizedText}</div>`;
        chatStreamDiv.appendChild(messageDiv);
        chatStreamDiv.scrollTop = chatStreamDiv.scrollHeight;
        return;
    }

    // 兼容旧版测试页 UI
    if (!conversationDiv) return;
    const lastMessage = conversationDiv.lastElementChild;
    const currentRoleClass = isUser ? 'user' : 'server';
    if (
        lastMessage &&
        lastMessage.classList.contains('message') &&
        lastMessage.classList.contains(currentRoleClass) &&
        ((lastMessage.textContent || '').trim() === normalizedText)
    ) {
        return;
    }

    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${isUser ? 'user' : 'server'}`;
    messageDiv.textContent = normalizedText;
    conversationDiv.appendChild(messageDiv);
    conversationDiv.scrollTop = conversationDiv.scrollHeight;
}
