// Окно входящего звонка.
// Держит постоянный WebSocket /ws/incoming/ и показывает окно «Ответить / Сбросить» + играет рингтон

(function () {
  if (window.__incomingCallInit) return; // Не запускаем дважды, если скрипт подключён и в base.html, и в блоке страницы
  window.__incomingCallInit = true;

  // На странице самого звонка (есть #remoteWrapper) окно не нужно - там свой сокет, и пользователь уже в звонке
  if (document.getElementById('remoteWrapper')) return;

  let socket = null;
  let current = null;      // текущий входящий вызов: { room, url, caller }
  let overlay = null;      // DOM-окно вызова

  // Рингтон
  const ringtone = new Audio('/static/sounds/ringtone.mp3');
  ringtone.loop = true;

  function startRingtone() {
    ringtone.currentTime = 0;
    ringtone.play().catch(() => {
      // Браузер запрещает звук, пока пользователь не взаимодействовал со страницей
      // Окно уже показано, звук включится при первом клике/нажатии
      const retry = () => {
        if (current) ringtone.play().catch(() => {});
        ['click', 'keydown', 'touchstart'].forEach(ev => document.removeEventListener(ev, retry));
      };
      ['click', 'keydown', 'touchstart'].forEach(ev => document.addEventListener(ev, retry));
    });
  }

  function stopRingtone() {
    ringtone.pause();
    ringtone.currentTime = 0;
  }

  // Окно вызова
  function showIncoming(call) {
    if (current) return; // Уже идёт другой вызов - второй не показываем
    current = call;

    overlay = document.createElement('div');
    overlay.className = 'position-fixed top-0 start-0 w-100 h-100 d-flex align-items-center justify-content-center';
    overlay.style.cssText = 'background: rgba(0,0,0,.6); z-index: 2000;';
    overlay.innerHTML = `
      <div class="card incoming-card shadow-lg border rounded-4 text-center p-4" style="width: 300px;">
        <div class="small opacity-75 mb-1">Входящий звонок</div>
        <div id="incomingAvatar" class="rounded-circle overflow-hidden bg-secondary d-flex align-items-center justify-content-center fw-normal fs-1 mx-auto mb-3" style="width: 100px; height: 100px;"></div>
        <h4 class="fw-bold mb-4"></h4>
        <div class="d-flex justify-content-center gap-4">
          <button id="incomingDeclineBtn" class="btn btn-danger rounded-circle p-0" style="width:56px;height:56px;" title="Сбросить">
          <i class="bi bi-telephone-minus" style="font-size: 24px;"></i>
          </button>

          <button id="incomingAnswerBtn" class="btn btn-success rounded-circle p-0" style="width:56px;height:56px;" title="Ответить">
          <i class="bi bi-telephone" style="font-size: 24px;"></i>
          </button>
        </div>
      </div>`;

    // Подпись и имя только после создания разметки выше
    overlay.querySelector('.small').textContent =
      call.audio ? 'Входящий аудиозвонок' : 'Входящий видеозвонок';
    overlay.querySelector('h4').textContent = call.caller || 'Неизвестно';

    const av = overlay.querySelector('#incomingAvatar');
    if (call.avatar) {
      const img = document.createElement('img');
      img.src = call.avatar;
      img.className = 'w-100 h-100 object-fit-cover';
      av.appendChild(img);
    } else {
      av.textContent = (call.caller || '?').charAt(0).toUpperCase();
    }

    document.body.appendChild(overlay);

    // Вызов считаем активным только когда окно успешно создано
    startRingtone();

    overlay.querySelector('#incomingAnswerBtn').onclick = () => {
      stopRingtone();
      window.location.href = call.url;
    };

    overlay.querySelector('#incomingDeclineBtn').onclick = () => {
      if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'decline', room: call.room }));
      }
      hideIncoming();
    };
  }

  function hideIncoming() {
    stopRingtone();
    if (overlay) { overlay.remove(); overlay = null; }
    current = null;
  }

  // WebSocket
  function connect() {
    const proto = window.location.protocol === 'https:' ? 'wss://' : 'ws://';
    socket = new WebSocket(`${proto}${window.location.host}/ws/incoming/`);

    socket.onmessage = ev => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch (e) { return; }

      if (msg.type === 'incoming-call') {
        showIncoming({ room: msg.room, url: msg.url, caller: msg.caller, audio: msg.audio, avatar: msg.avatar });      } else if (msg.type === 'call-cancelled') {
        // Звонящий бросил трубку, пока мы не ответили: закрываем окно (только если это тот же вызов)
        if (current && current.room === msg.room) hideIncoming();
      }
    };

    // Сокет должен жить постоянно: при обрыве переподключаемся через 3 с.
    socket.onclose = () => setTimeout(connect, 3000);
  }

  connect();
})();
