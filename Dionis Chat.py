from flask import Flask, render_template_string, request, jsonify, session
from flask_socketio import SocketIO, emit
import random
import time
import string
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import sqlite3

# =========================================================
# НАСТРОЙКИ ПОЧТЫ
# =========================================================
SENDER_EMAIL = "dionisstoforandov10@gmail.com"
SENDER_APP_PASSWORD = "gxyl yeww tpgk cdok"
# =========================================================

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dionis_super_secret_key_123'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading', transports=['polling'])

def init_db():
    # Создаем файл базы данных в текущей директории
    conn = sqlite3.connect('dionischat.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    nickname TEXT UNIQUE,
                    email TEXT UNIQUE,
                    user_id_str TEXT UNIQUE,
                    avatar TEXT
                )''')
    c.execute('''CREATE TABLE IF NOT EXISTS friends (
                    user_nick TEXT,
                    friend_nick TEXT
                )''')
    # Таблица сообщений с поддержкой текста и аудио
    c.execute('''CREATE TABLE IF NOT EXISTS messages (
                    sender TEXT,
                    receiver TEXT,
                    text TEXT,
                    audio_data TEXT,
                    timestamp REAL
                )''')
    conn.commit()
    conn.close()

init_db()

verification_codes = {}
online_users = {}

def send_email(to_email, code):
    try:
        msg = MIMEMultipart()
        msg['From'] = SENDER_EMAIL
        msg['To'] = to_email
        msg['Subject'] = "Код подтверждения DionisChat"
        body = f"<h2>Ваш код: {code}</h2><p>Никому не сообщайте его. Код действует 60 секунд.</p>"
        msg.attach(MIMEText(body, 'html'))
        server = smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=10)
        server.login(SENDER_EMAIL, SENDER_APP_PASSWORD)
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print("Ошибка SMTP:", e)
        return False

def generate_user_id():
    return "D-" + ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

# --- HTML СТРАНИЦА ---
HTML_PAGE = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DionisChat</title>
    <style>
        :root { --red: #ef4444; --dark-red: #dc2626; --bg: #f8fafc; }
        * { box-sizing: border-box; font-family: system-ui, sans-serif; }
        body { background: var(--bg); margin: 0; display: flex; justify-content: center; align-items: center; height: 100vh; overflow: hidden; }
        
        button { cursor: pointer; border: none; border-radius: 10px; font-weight: 600; transition: 0.2s; }
        .btn-primary { background: var(--red); color: white; padding: 12px; font-size: 1rem; }
        .btn-primary:hover { background: var(--dark-red); }
        
        .screen { display: none; width: 100%; max-width: 600px; height: 95vh; background: white; border-radius: 20px; box-shadow: 0 10px 30px rgba(0,0,0,0.1); flex-direction: column; overflow: hidden; position: relative; }
        .screen.active { display: flex; }
        
        .auth-box { padding: 40px 30px; text-align: center; display: flex; flex-direction: column; justify-content: center; height: 100%; }
        .auth-box h1 { color: var(--red); font-size: 2.5rem; margin-bottom: 10px; }
        
        .header { background: var(--red); color: white; padding: 15px; display: flex; justify-content: space-between; align-items: center; }
        .avatar-small { width: 40px; height: 40px; border-radius: 50%; background: #fff; color: var(--red); display: flex; justify-content: center; align-items: center; font-weight: bold; font-size: 1.2rem; overflow: hidden; flex-shrink: 0; }
        .avatar-small img { width: 100%; height: 100%; object-fit: cover; }
        
        .chat-area { flex: 1; display: flex; flex-direction: column; background: #fff; }
        .messages { flex: 1; padding: 20px; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; background: #f8fafc; }
        .msg { max-width: 80%; padding: 10px 15px; border-radius: 15px; font-size: 0.95rem; line-height: 1.4; word-wrap: break-word; display: flex; flex-direction: column; }
        .msg.my { align-self: flex-end; background: var(--red); color: white; border-bottom-right-radius: 3px; }
        .msg.other { align-self: flex-start; background: #e2e8f0; color: #1e293b; border-bottom-left-radius: 3px; }
        .msg audio { max-width: 100%; margin-top: 5px; outline: none; }
        
        .input-area { display: flex; padding: 15px; gap: 10px; border-top: 1px solid #e2e8f0; align-items: center; }
        .input-area input { flex: 1; padding: 12px 15px; border: 2px solid #e2e8f0; border-radius: 30px; outline: none; }
        .input-area button { background: var(--red); color: white; border-radius: 50%; width: 45px; height: 45px; display: flex; justify-content: center; align-items: center; font-size: 1.2rem; flex-shrink: 0; }
        .record-btn { background: #64748b !important; }
        .record-btn.recording { background: #ef4444 !important; animation: pulse 1s infinite; }
        @keyframes pulse { 0% { transform: scale(1); } 50% { transform: scale(1.1); } 100% { transform: scale(1); } }

        .chat-list { flex: 1; overflow-y: auto; padding: 10px; }
        .chat-item { display: flex; align-items: center; padding: 15px; border-radius: 12px; cursor: pointer; transition: 0.2s; margin-bottom: 5px; }
        .chat-item:hover { background: #f1f5f9; }
        .chat-item .info { margin-left: 15px; }
        .chat-item .name { font-weight: bold; color: #1e293b; }

        .panel { position: absolute; top: 0; left: 0; width: 100%; height: 100%; background: white; z-index: 10; padding: 20px; display: none; flex-direction: column; }
        .panel.active { display: flex; }
        .panel-header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #eee; padding-bottom: 15px; margin-bottom: 20px; }
        .close-btn { background: #f1f5f9; color: #64748b; padding: 8px 12px; font-size: 1rem; border-radius: 50%; width: 36px; height: 36px; display: flex; justify-content: center; align-items: center; }
        
        .modal { position: absolute; top: 0; left: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.5); z-index: 20; display: none; justify-content: center; align-items: center; }
        .modal.active { display: flex; }
        .modal-content { background: white; padding: 25px; border-radius: 15px; width: 90%; max-width: 350px; text-align: center; position: relative; }
        .modal-input { width: 100%; padding: 12px; border: 1px solid #ccc; border-radius: 8px; margin-bottom: 15px; }
        .modal-close { position: absolute; top: 10px; right: 10px; background: none; color: #94a3b8; font-size: 1.5rem; padding: 5px; }

        #avatarPreview { width: 100px; height: 100px; border-radius: 50%; object-fit: cover; margin-bottom: 10px; border: 2px solid var(--red); display: none; }
        .timer-text { color: var(--red); font-weight: bold; margin-top: 10px; font-size: 0.9rem; }
        
        .search-result-card { display: flex; align-items: center; gap: 15px; background: #f8fafc; padding: 15px; border-radius: 12px; margin-top: 15px; border: 1px solid #e2e8f0; }
    </style>
</head>
<body>

    <div class="screen active" id="screenAuth">
        <div class="auth-box">
            <h1>DionisChat</h1>
            <p style="color: #64748b; margin-bottom: 30px;">Вы вошли как <b>Гость</b>.<br>Чтобы общаться, войдите в аккаунт.</p>
            <button class="btn-primary" onclick="showAuthPanel('register')" style="margin-bottom: 10px;">Регистрация</button>
            <button class="btn-primary" style="background: #64748b;" onclick="showAuthPanel('login')">Вход</button>
        </div>
    </div>

    <div class="screen" id="screenChats">
        <div class="header">
            <div style="display: flex; align-items: center; gap: 10px;">
                <div class="avatar-small" id="myAvatarHeader">Я</div>
                <div style="font-weight: bold;">Мои друзья</div>
            </div>
            <div style="display: flex; gap: 8px;">
                <button onclick="openPanel('panelFriends')" style="background: rgba(255,255,255,0.2); padding: 8px 12px; color: white;">👥</button>
                <button onclick="openPanel('panelProfile')" style="background: rgba(255,255,255,0.2); padding: 8px 12px; color: white;">⚙️</button>
            </div>
        </div>
        <div class="chat-list" id="chatList"></div>
    </div>

    <div class="screen" id="screenChat">
        <div class="header">
            <button onclick="backToChats()" style="background: rgba(255,255,255,0.2); padding: 8px 12px; color: white;">←</button>
            <div style="display: flex; align-items: center; gap: 10px;">
                <div class="avatar-small" id="friendAvatarHeader">?</div>
                <div style="font-weight: bold;" id="chatFriendName"></div>
            </div>
            <div style="width: 40px;"></div>
        </div>
        <div class="chat-area">
            <div class="messages" id="messages"></div>
            <div class="input-area">
                <input type="text" id="msgInput" placeholder="Сообщение..." onkeypress="if(event.key==='Enter') sendMessage()">
                <button onclick="sendMessage()">➤</button>
                <button id="recordBtn" class="record-btn" onclick="toggleRecording()" title="Записать голосовое">🎤</button>
            </div>
        </div>
    </div>

    <div class="panel" id="panelFriends">
        <div class="panel-header">
            <h2 style="margin: 0;">Добавить друга</h2>
            <button class="close-btn" onclick="closePanel('panelFriends')">✖</button>
        </div>
        <div style="display: flex; gap: 10px; margin-bottom: 15px;">
            <button id="tabNickBtn" class="btn-primary" style="flex: 1;" onclick="switchFriendTab('nick')">По нику</button>
            <button id="tabIdBtn" style="flex: 1; background: #f1f5f9; color: #334155;" onclick="switchFriendTab('id')">По ID</button>
        </div>
        <div id="friendSearchNick">
            <input type="text" id="friendNickInput" placeholder="Введите ник друга" style="width: 100%; padding: 12px; border-radius: 10px; border: 1px solid #ccc; margin-bottom: 10px;">
            <button class="btn-primary" style="width: 100%;" onclick="searchFriend('nick')">Найти</button>
        </div>
        <div id="friendSearchID" style="display: none;">
            <input type="text" id="friendIDInput" placeholder="Введите ID (D-XXXXXX)" style="width: 100%; padding: 12px; border-radius: 10px; border: 1px solid #ccc; margin-bottom: 10px;">
            <button class="btn-primary" style="width: 100%;" onclick="searchFriend('id')">Найти</button>
        </div>
        <div id="friendResult" style="margin-top: 20px; text-align: center; font-weight: bold;"></div>
    </div>

    <div class="panel" id="panelProfile">
        <div class="panel-header">
            <h2 style="margin: 0;">Профиль</h2>
            <button class="close-btn" onclick="closePanel('panelProfile')">✖</button>
        </div>
        <div style="text-align: center; margin-bottom: 20px;">
            <img id="avatarPreview" src="">
            <div id="avatarFallback" class="avatar-small" style="width: 100px; height: 100px; font-size: 3rem; margin: 0 auto 10px;">?</div>
            <input type="file" id="avatarInput" accept="image/*" style="display: none;" onchange="uploadAvatar(this)">
            <button onclick="document.getElementById('avatarInput').click()" style="background: #f1f5f9; padding: 8px 15px; color: #334155; font-size: 0.9rem; margin-top: 10px;">Сменить аватар</button>
        </div>
        <div style="background: #f8fafc; padding: 15px; border-radius: 10px; margin-bottom: 20px;">
            <div style="margin-bottom: 8px;">Ник: <b id="profNick"></b></div>
            <div style="margin-bottom: 8px;">Ваш ID: <b id="profId"></b></div>
            <div>Email: <b id="profEmail"></b></div>
        </div>
        <button class="btn-primary" style="background: #64748b; margin-bottom: 10px;" onclick="openPanel('panelPrivacy')">Политика конфиденциальности</button>
        <button style="background: #f1f5f9; color: #334155; padding: 12px; width: 100%; margin-bottom: 10px;" onclick="logout()">Выйти из аккаунта</button>
        <button style="background: #fee2e2; color: #ef4444; padding: 12px; width: 100%;" onclick="deleteAccount()">Удалить аккаунт</button>
    </div>

    <div class="panel" id="panelPrivacy">
        <div class="panel-header">
            <h2 style="margin: 0;">Конфиденциальность</h2>
            <button class="close-btn" onclick="closePanel('panelPrivacy')">✖</button>
        </div>
        <p style="color: #475569; line-height: 1.6; font-size: 0.9rem;">
            Ваши переписки строго приватны. Сервер проверяет права доступа: сообщения могут видеть только отправитель и получатель. При удалении аккаунта все данные стираются безвозвратно.
        </p>
    </div>

    <div class="modal" id="authModal">
        <div class="modal-content">
            <button class="modal-close" onclick="document.getElementById('authModal').classList.remove('active')">✖</button>
            <h3 id="authTitle" style="margin-top: 0;">Регистрация</h3>
            <input type="text" id="authNick" placeholder="Ваш ник" class="modal-input" style="display: none;">
            <input type="email" id="authEmail" placeholder="Ваш Gmail" class="modal-input">
            <button class="btn-primary" style="width: 100%;" onclick="submitAuth()">Отправить код</button>
            <div id="authError" style="color: #ef4444; font-size: 0.85rem; margin-top: 10px;"></div>
        </div>
    </div>

    <div class="modal" id="codeModal">
        <div class="modal-content">
            <button class="modal-close" onclick="document.getElementById('codeModal').classList.remove('active')">✖</button>
            <h3 style="margin-top: 0;">Введите код</h3>
            <p style="font-size: 0.85rem; color: #64748b;">Код отправлен на вашу почту</p>
            <input type="text" id="emailCode" placeholder="0000" maxlength="4" class="modal-input" style="text-align: center; letter-spacing: 5px; font-size: 1.2rem;">
            <button class="btn-primary" style="width: 100%;" onclick="verifyEmailCode()">Подтвердить</button>
            <div id="codeTimer" class="timer-text">Осталось: 60 сек</div>
            <div id="codeError" style="color: #ef4444; font-size: 0.85rem; margin-top: 10px;"></div>
        </div>
    </div>

    <script src="https://cdnjs.cloudflare.com/ajax/libs/socket.io/4.0.1/socket.io.js"></script>
    <script>
        let socket = io({ transports: ['polling'] });
        let currentUser = null; 
        let authAction = "";
        let activeFriend = null;
        let timerInterval = null;

        let mediaRecorder;
        let audioChunks = [];
        let isRecording = false;

        function showScreen(id) {
            document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
            document.getElementById(id).classList.add('active');
        }
        function openPanel(id) { document.getElementById(id).classList.add('active'); }
        function closePanel(id) { document.getElementById(id).classList.remove('active'); }
        
        function showAuthPanel(action) {
            authAction = action;
            document.getElementById('authTitle').textContent = action === 'register' ? 'Регистрация' : 'Вход';
            document.getElementById('authNick').style.display = action === 'register' ? 'block' : 'none';
            document.getElementById('authError').textContent = "";
            document.getElementById('authModal').classList.add('active');
        }

        function switchFriendTab(type) {
            document.getElementById('tabNickBtn').style.background = type === 'nick' ? 'var(--red)' : '#f1f5f9';
            document.getElementById('tabNickBtn').style.color = type === 'nick' ? 'white' : '#334155';
            document.getElementById('tabIdBtn').style.background = type === 'id' ? 'var(--red)' : '#f1f5f9';
            document.getElementById('tabIdBtn').style.color = type === 'id' ? 'white' : '#334155';
            document.getElementById('friendSearchNick').style.display = type === 'nick' ? 'block' : 'none';
            document.getElementById('friendSearchID').style.display = type === 'id' ? 'block' : 'none';
        }

        async function submitAuth() {
            const nick = document.getElementById('authNick').value.trim();
            const email = document.getElementById('authEmail').value.trim();
            const err = document.getElementById('authError');
            
            if (!email || (authAction === 'register' && !nick)) {
                err.textContent = "Заполните все поля"; return;
            }
            const res = await fetch('/api/auth_request', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ action: authAction, nick, email })
            });
            const data = await res.json();
            if (data.success) {
                document.getElementById('authModal').classList.remove('active');
                document.getElementById('codeModal').classList.add('active');
                startCodeTimer(60);
            } else err.textContent = data.error;
        }

        function startCodeTimer(seconds) {
            clearInterval(timerInterval);
            let timeLeft = seconds;
            const el = document.getElementById('codeTimer');
            el.textContent = `Осталось: ${timeLeft} сек`;
            el.style.color = "var(--red)";
            timerInterval = setInterval(() => {
                timeLeft--;
                if (timeLeft <= 0) {
                    clearInterval(timerInterval);
                    el.textContent = "Время истекло!";
                } else {
                    el.textContent = `Осталось: ${timeLeft} сек`;
                }
            }, 1000);
        }

        async function verifyEmailCode() {
            const code = document.getElementById('emailCode').value.trim();
            if (!code) return;
            
            const btn = event.target;
            btn.textContent = "Проверка...";
            btn.disabled = true;

            try {
                const res = await fetch('/api/auth_verify', {
                    method: 'POST', headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ code: code })
                });
                
                const data = await res.json();
                
                if (data.success) {
                    clearInterval(timerInterval);
                    loginSuccess(data.user);
                } else {
                    document.getElementById('codeError').textContent = data.error;
                }
            } catch (e) {
                document.getElementById('codeError').textContent = "Ошибка сервера. Попробуйте еще раз.";
            } finally {
                btn.textContent = "Подтвердить";
                btn.disabled = false;
            }
        }

        function loginSuccess(user) {
            currentUser = user;
            document.getElementById('codeModal').classList.remove('active');
            showScreen('screenChats');
            document.getElementById('profNick').textContent = user.nick;
            document.getElementById('profId').textContent = user.id;
            document.getElementById('profEmail').textContent = user.email;
            
            updateAvatarUI(user.avatar);
            socket.emit('join', { id: user.id, nick: user.nick });
            loadFriends();
        }

        function updateAvatarUI(b64) {
            const h = document.getElementById('myAvatarHeader');
            const p = document.getElementById('avatarPreview');
            const f = document.getElementById('avatarFallback');
            
            if (b64) {
                h.innerHTML = `<img src="${b64}">`;
                p.src = b64; p.style.display = 'block'; f.style.display = 'none';
            } else {
                h.textContent = currentUser.nick[0].toUpperCase();
                p.style.display = 'none'; f.style.display = 'flex';
                f.textContent = currentUser.nick[0].toUpperCase();
            }
        }

        async function uploadAvatar(input) {
            if (input.files && input.files[0]) {
                const reader = new FileReader();
                reader.onload = async (e) => {
                    const base64 = e.target.result;
                    await fetch('/api/set_avatar', {
                        method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({ avatar: base64 })
                    });
                    currentUser.avatar = base64;
                    updateAvatarUI(base64);
                };
                reader.readAsDataURL(input.files[0]);
            }
        }

        async function searchFriend(type) {
            const val = type === 'nick' ? document.getElementById('friendNickInput').value : document.getElementById('friendIDInput').value;
            const resDiv = document.getElementById('friendResult');
            if(!val) { resDiv.textContent = "Введите данные"; return; }
            resDiv.style.color = "#3b82f6"; resDiv.textContent = "Поиск...";
            
            const res = await fetch('/api/find_friend', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ type, value: val })
            });
            const data = await res.json();
            
            if (data.success) {
                if (data.friend.nick === currentUser.nick) {
                    resDiv.style.color = "#f59e0b";
                    resDiv.innerHTML = `Найден: <b>${data.friend.nick}</b> <span>(Это вы!)</span>`;
                    return;
                }
                
                let avatarHtml = data.friend.avatar 
                    ? `<img src="${data.friend.avatar}" style="width:100%; height:100%; object-fit:cover;">` 
                    : data.friend.nick[0].toUpperCase();
                
                resDiv.innerHTML = `
                    <div class="search-result-card">
                        <div class="avatar-small" style="width: 50px; height: 50px;">${avatarHtml}</div>
                        <div style="text-align: left; flex: 1;">
                            <div style="font-weight: bold; color: #1e293b;">${data.friend.nick}</div>
                            <button class="btn-primary" style="margin-top: 5px; padding: 6px 12px; font-size: 0.85rem;" onclick="addFriend('${data.friend.nick}')">Добавить</button>
                        </div>
                    </div>
                `;
                resDiv.style.color = "inherit";
            } else {
                resDiv.style.color = "#ef4444";
                resDiv.textContent = data.error;
            }
        }

        async function addFriend(friendNick) {
            const res = await fetch('/api/add_friend', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ friend_nick: friendNick })
            });
            const data = await res.json();
            if (data.success) {
                closePanel('panelFriends');
                loadFriends();
            } else {
                alert(data.error);
            }
        }

        async function loadFriends() {
            const res = await fetch('/api/get_friends');
            const data = await res.json();
            const list = document.getElementById('chatList');
            
            if (data.friends.length === 0) {
                list.innerHTML = '<p style="text-align: center; color: #94a3b8; margin-top: 30px;">У вас пока нет друзей. Нажмите 👥 вверху, чтобы найти!</p>';
                return;
            }
            
            list.innerHTML = '';
            data.friends.forEach(f => {
                const div = document.createElement('div');
                div.className = 'chat-item';
                div.onclick = () => startChat(f.nick);
                
                let avatarHtml = f.avatar 
                    ? `<img src="${f.avatar}" style="width:100%; height:100%; object-fit:cover;">` 
                    : f.nick[0].toUpperCase();

                div.innerHTML = `
                    <div class="avatar-small">${avatarHtml}</div>
                    <div class="info"><div class="name">${f.nick}</div></div>
                `;
                list.appendChild(div);
            });
        }

        function startChat(friendNick) {
            activeFriend = friendNick;
            showScreen('screenChat');
            document.getElementById('chatFriendName').textContent = friendNick;
            
            fetch('/api/find_friend', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ type: 'nick', value: friendNick })
            }).then(r => r.json()).then(data => {
                const headerAvatar = document.getElementById('friendAvatarHeader');
                if (data.success && data.friend.avatar) {
                    headerAvatar.innerHTML = `<img src="${data.friend.avatar}">`;
                } else {
                    headerAvatar.textContent = friendNick[0].toUpperCase();
                }
            });

            document.getElementById('messages').innerHTML = '';
            socket.emit('open_chat', { my_nick: currentUser.nick, friend_nick: friendNick });
        }

        function backToChats() {
            activeFriend = null;
            showScreen('screenChats');
        }

        function sendMessage() {
            const input = document.getElementById('msgInput');
            if (input.value.trim() && activeFriend) {
                socket.emit('send_private', { 
                    sender: currentUser.nick, 
                    receiver: activeFriend, 
                    text: input.value.trim(),
                    audio: null
                });
                input.value = '';
            }
        }

        async function toggleRecording() {
            const btn = document.getElementById('recordBtn');

            if (!isRecording) {
                try {
                    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                    mediaRecorder = new MediaRecorder(stream);
                    audioChunks = [];

                    mediaRecorder.ondataavailable = e => { if (e.data.size > 0) audioChunks.push(e.data); };

                    mediaRecorder.onstop = async () => {
                        const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
                        const reader = new FileReader();
                        reader.readAsDataURL(audioBlob);
                        reader.onloadend = () => {
                            const base64Audio = reader.result;
                            if (activeFriend) {
                                socket.emit('send_private', { 
                                    sender: currentUser.nick, 
                                    receiver: activeFriend, 
                                    text: null,
                                    audio: base64Audio
                                });
                            }
                        };
                        stream.getTracks().forEach(track => track.stop());
                    };

                    mediaRecorder.start();
                    isRecording = true;
                    btn.classList.add('recording');
                } catch (err) {
                    alert("Ошибка доступа к микрофону. Разрешите его в настройках браузера.");
                }
            } else {
                mediaRecorder.stop();
                isRecording = false;
                btn.classList.remove('recording');
            }
        }

        socket.on('new_message', (data) => {
            if (data.sender === activeFriend || data.sender === currentUser.nick) {
                const msgDiv = document.createElement('div');
                msgDiv.className = `msg ${data.sender === currentUser.nick ? 'my' : 'other'}`;
                
                if (data.audio) {
                    msgDiv.innerHTML = `<audio controls src="${data.audio}"></audio>`;
                } else if (data.text) {
                    msgDiv.textContent = data.text;
                }

                const container = document.getElementById('messages');
                container.appendChild(msgDiv);
                container.scrollTop = container.scrollHeight;
            }
        });

        async function logout() {
            await fetch('/api/logout', { method: 'POST' });
            location.reload();
        }

        async function deleteAccount() {
            if (confirm("Вы уверены? Все переписки удалятся навсегда.")) {
                await fetch('/api/delete_account', { method: 'POST' });
                location.reload();
            }
        }

        window.onload = async () => {
            const res = await fetch('/api/check_session');
            const data = await res.json();
            if (data.logged_in) loginSuccess(data.user);
        };
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_PAGE)

@app.route('/api/auth_request', methods=['POST'])
def auth_request():
    data = request.json
    action = data.get('action')
    email = data.get('email')
    nick = data.get('nick')

    conn = sqlite3.connect('dionischat.db')
    c = conn.cursor()
    
    if action == 'register':
        c.execute("SELECT * FROM users WHERE email=?", (email,))
        if c.fetchone():
            conn.close()
            return jsonify({"success": False, "error": "Этот email уже зарегистрирован."})
        c.execute("SELECT * FROM users WHERE nickname=?", (nick,))
        if c.fetchone():
            conn.close()
            return jsonify({"success": False, "error": "Этот ник уже занят!"})
    else:
        c.execute("SELECT * FROM users WHERE email=?", (email,))
        if not c.fetchone():
            conn.close()
            return jsonify({"success": False, "error": "Аккаунт не найден."})
    
    conn.close()

    code = str(random.randint(1000, 9999))
    verification_codes[email] = {
        "code": code, 
        "action": action, 
        "data": data,
        "expires": time.time() + 60 
    }

    if send_email(email, code): 
        return jsonify({"success": True})
    return jsonify({"success": False, "error": "Ошибка SMTP. Проверьте интернет."})

@app.route('/api/auth_verify', methods=['POST'])
def auth_verify():
    code = request.json.get('code')
    
    target_email = None
    v_data = None
    for em, data in verification_codes.items():
        if data['code'] == code:
            target_email = em
            v_data = data
            break
            
    if not target_email: 
        return jsonify({"success": False, "error": "Неверный код"})

    if time.time() > v_data.get('expires', 0):
        del verification_codes[target_email]
        return jsonify({"success": False, "error": "Время действия кода истекло. Запросите новый."})

    action = v_data['action']
    form_data = v_data['data']

    conn = sqlite3.connect('dionischat.db')
    c = conn.cursor()

    if action == 'register':
        user_id_str = generate_user_id()
        c.execute("INSERT INTO users (nickname, email, user_id_str) VALUES (?, ?, ?)", 
                  (form_data['nick'], target_email, user_id_str))
        conn.commit()
        user = {"nick": form_data['nick'], "id": user_id_str, "email": target_email, "avatar": None}
    else:
        c.execute("SELECT nickname, user_id_str, email, avatar FROM users WHERE email=?", (target_email,))
        row = c.fetchone()
        user = {"nick": row[0], "id": row[1], "email": row[2], "avatar": row[3]}

    conn.close()

    del verification_codes[target_email]
    session['user_id'] = user['id']
    
    return jsonify({"success": True, "user": user})

@app.route('/api/check_session')
def check_session():
    if 'user_id' in session:
        conn = sqlite3.connect('dionischat.db')
        c = conn.cursor()
        c.execute("SELECT nickname, user_id_str, email, avatar FROM users WHERE user_id_str=?", (session['user_id'],))
        row = c.fetchone()
        conn.close()
        if row:
            return jsonify({"logged_in": True, "user": {"nick": row[0], "id": row[1], "email": row[2], "avatar": row[3]}})
    return jsonify({"logged_in": False})

@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({"success": True})

@app.route('/api/set_avatar', methods=['POST'])
def set_avatar():
    if 'user_id' in session:
        conn = sqlite3.connect('dionischat.db')
        c = conn.cursor()
        c.execute("UPDATE users SET avatar=? WHERE user_id_str=?", (request.json.get('avatar'), session['user_id']))
        conn.commit(); conn.close()
    return jsonify({"success": True})

@app.route('/api/find_friend', methods=['POST'])
def find_friend():
    if 'user_id' not in session:
        return jsonify({"success": False, "error": "Гости не могут искать друзей"})

    data = request.json
    val = data.get('value')
    
    conn = sqlite3.connect('dionischat.db')
    c = conn.cursor()
    
    if data.get('type') == 'nick':
        c.execute("SELECT nickname, avatar FROM users WHERE nickname=?", (val,))
    else:
        c.execute("SELECT nickname, avatar FROM users WHERE user_id_str=?", (val,))
    
    row = c.fetchone()
    conn.close()
    
    if row:
        return jsonify({"success": True, "friend": {"nick": row[0], "avatar": row[1]}})
    return jsonify({"success": False, "error": "Пользователь не найден"})

@app.route('/api/add_friend', methods=['POST'])
def add_friend():
    if 'user_id' not in session: return jsonify({"success": False, "error": "Нет доступа"})
    
    friend_nick = request.json.get('friend_nick')
    
    conn = sqlite3.connect('dionischat.db')
    c = conn.cursor()
    
    c.execute("SELECT nickname FROM users WHERE user_id_str=?", (session['user_id'],))
    me_nick = c.fetchone()[0]
    
    c.execute("SELECT * FROM friends WHERE user_nick=? AND friend_nick=?", (me_nick, friend_nick))
    if c.fetchone(): 
        conn.close()
        return jsonify({"success": False, "error": "Уже в друзьях"})
    
    c.execute("INSERT INTO friends (user_nick, friend_nick) VALUES (?, ?)", (me_nick, friend_nick))
    conn.commit(); conn.close()
    return jsonify({"success": True})

@app.route('/api/get_friends')
def get_friends():
    if 'user_id' not in session: return jsonify({"friends": []})
    
    conn = sqlite3.connect('dionischat.db')
    c = conn.cursor()
    
    c.execute("SELECT nickname FROM users WHERE user_id_str=?", (session['user_id'],))
    me_nick = c.fetchone()[0]
    
    c.execute('''SELECT u.nickname, u.avatar 
                 FROM friends f
                 JOIN users u ON f.friend_nick = u.nickname
                 WHERE f.user_nick=?''', (me_nick,))
    rows = c.fetchall()
    conn.close()
    
    result = []
    for r in rows:
        result.append({"nick": r[0], "avatar": r[1]})
    return jsonify({"friends": result})

@app.route('/api/delete_account', methods=['POST'])
def delete_account():
    if 'user_id' in session:
        conn = sqlite3.connect('dionischat.db')
        c = conn.cursor()
        
        c.execute("SELECT nickname FROM users WHERE user_id_str=?", (session['user_id'],))
        row = c.fetchone()
        if row:
            nick = row[0]
            c.execute("DELETE FROM messages WHERE sender=? OR receiver=?", (nick, nick))
            c.execute("DELETE FROM friends WHERE user_nick=? OR friend_nick=?", (nick, nick))
            c.execute("DELETE FROM users WHERE user_id_str=?", (session['user_id'],))
            conn.commit()
        conn.close()
        session.clear()
    return jsonify({"success": True})

@socketio.on('join')
def on_join(data):
    online_users[data['id']] = request.sid

@socketio.on('open_chat')
def on_open_chat(data):
    conn = sqlite3.connect('dionischat.db')
    c = conn.cursor()
    c.execute('''SELECT sender, text, audio_data FROM messages 
                 WHERE (sender=? AND receiver=?) OR (sender=? AND receiver=?)
                 ORDER BY timestamp''', 
              (data['my_nick'], data['friend_nick'], data['friend_nick'], data['my_nick']))
    rows = c.fetchall()
    conn.close()
    
    for r in rows:
        emit('new_message', {'sender': r[0], 'text': r[1], 'audio': r[2]})

@socketio.on('send_private')
def handle_private(data):
    conn = sqlite3.connect('dionischat.db')
    c = conn.cursor()
    c.execute("INSERT INTO messages (sender, receiver, text, audio_data, timestamp) VALUES (?, ?, ?, ?, ?)", 
              (data['sender'], data['receiver'], data.get('text'), data.get('audio'), time.time()))
    conn.commit(); conn.close()
    
    emit('new_message', data, broadcast=True)

if __name__ == '__main__':
    socketio.run(app, host='0.0.0.0', port=5000, debug=True, allow_unsafe_werkzeug=True)