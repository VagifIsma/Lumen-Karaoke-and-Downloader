// Keep the original UI strings so changing language never reloads a live session.
(() => {
  const button = document.getElementById("language");
  let ru = false;
  try { ru = localStorage.getItem("lumen.lang") === "ru"; } catch {}
  const requested = new URLSearchParams(location.search).get("lang");
  if (["ru","en"].includes(requested) && document.getElementById("battle")) {
    ru = requested === "ru";
    try { localStorage.setItem("lumen.lang",requested); } catch {}
    history.replaceState(null,"",location.pathname+location.hash);
  }
  const strings = new Map(`
No players yet. Choose the folder containing your karaoke folders or create a song with Sing along.|Библиотека пуста. Укажите папку с караоке или создайте песню через «Петь с текстом».
Finish a karaoke split first.|Сначала разделите песню на вокал и минусовку.
Saved|Сохранено
Preparing stems|Подготовка дорожек
Starting…|Запуск…
Writing file|Запись файла
Loading Demucs… first run may download the model|Загрузка Demucs… При первом запуске может потребоваться скачивание модели.
Downloading Demucs model (first time)|Загрузка модели Demucs при первом запуске
Cancelled|Отменено
Cancelling…|Отмена…
GPU ran out of memory — retrying on CPU|Видеопамять закончилась. Повторяем на процессоре.
Paste a full YouTube video or playlist link.|Вставьте полную ссылку на видео или плейлист YouTube.
A conversion is already running.|Конвертация уже идёт.
Choose an audio file from your computer.|Выберите аудиофайл на компьютере.
Local files can be saved as MP3 or WAV.|Локальные файлы можно сохранить в MP3 или WAV.
Could not convert|Не удалось конвертировать
Host|Ведущий
Open this song from Karaoke library in Lumen.|Откройте песню из библиотеки караоке в Lumen.
Press Play to continue the queue.|Нажмите ▶ для продолжения очереди.
Lumen is unavailable. Reopen the library.|Lumen недоступен. Откройте библиотеку заново.
Another player is hosting the room.|Комнатой управляет другой плеер.
Host disconnected. Reopen the library.|Ведущий отключился. Откройте библиотеку заново.
Could not start recording.|Не удалось начать запись.
Save the original recording instead.|Сохраните исходную запись.
Keep the matching vocals file beside the instrumental.|Поместите файл вокала рядом с минусовкой.
Keep the instrumental file beside this page.|Поместите минусовку рядом с этой страницей.
No reference pitches. Regenerate the song with Sing along.|Нет эталонных нот. Заново создайте песню через «Петь с текстом».
Browser storage unavailable. Changes apply to this session.|Хранилище недоступно. Изменения действуют до закрытия страницы.
Classic|Классика
Chaos|Хаос
Team battle|Битва команд
Memory|По памяти
Sudden death|На выбывание
Roulette|Рулетка
Blind replay|Вслепую с повтором
Guess the song|Угадай песню
Reveal answer|Показать ответ
Play mix for participants|Включить микс участникам
Sing your assigned parts.|Пойте свои партии.
Voice effects change every 15 seconds. Use Together or record a mix.|Эффект голоса меняется каждые 15 секунд. Выберите «Вместе» или запишите микс.
Odd seats vs even seats. Highest team average wins.|Нечётные места против чётных. Побеждает команда с лучшей средней точностью.
Every third word is hidden.|Каждое третье слово скрыто.
Ten missed notes in a row knock you out.|После десяти промахов подряд участник выбывает.
Random handoffs at section boundaries. Watch the next singer.|Партии переходят случайному участнику. Следите, кто поёт дальше.
Record the mix in Blind. Ask everyone before recording and sharing the replay.|Запись микса в режиме «Вслепую». Сначала получите согласие всех на запись и общий повтор.
Room default|Как в комнате
My sound|Мой звук
My effect|Мой эффект
Mic offset|Задержка микрофона
Mic gain|Усиление микрофона
Test microphone|Проверить микрофон
Avatar|Аватар
Ready to sing|Я готов петь
Ready ✓|Готов ✓
Choose two or more singers.|Выберите минимум двух участников.
Choose Room singers for this mode.|В этом режиме выберите «Участники комнаты».
Check microphones and reconnect before starting.|Проверьте микрофоны и подключение перед стартом.
Replay unavailable. Save the mix locally.|Повтор недоступен. Сохраните микс на компьютере.
Loading…|Загрузка…
Start mic, wait for the song to load, then tap Ready to sing.|Включите микрофон, дождитесь загрузки песни и нажмите «Я готов петь».
Press Ready to sing on each device, then use Party → Use joined singers.|На каждом устройстве нажмите «Я готов петь», затем выберите «Комната → Распределить партии».
Loading song|Загрузка песни
Signalled ready|Готов петь
Play the mix only with permission. Connected singers at the start receive a temporary copy.|Включайте повтор только с разрешения. Участники, подключённые на старте, получат временную копию.
No survivors|Все выбыли
★ Perfect · ◆ Great · ● Good · ✕ Miss|★ Идеально · ◆ Отлично · ● Хорошо · ✕ Мимо
No songs yet. Choose Karaoke to create a song.|Библиотека пуста. Выберите «Караоке», чтобы добавить песню.
Use CPU|Перейти на процессор
Use NVIDIA|Включить NVIDIA
Enable NVIDIA · 2.3 GB|Ускорение NVIDIA · 2,3 ГБ
Preparing acceleration…|Настраиваем ускорение…
Free 10 GB for NVIDIA setup.|Освободите 10 ГБ для установки компонентов NVIDIA.
Could not switch acceleration. Check your NVIDIA driver or use CPU.|Не удалось переключить ускорение. Проверьте драйвер NVIDIA или используйте процессор.
GPU unavailable. Retrying on CPU…|Видеокарта недоступна. Повторяем на процессоре…
Song language|Язык песни
Auto|Авто
Keep in library after closing|Оставить в библиотеке после выхода
Karaoke opens automatically. No song folder is created.|Караоке откроется автоматически. Отдельная папка для песни не создаётся.
Karaoke opened.|Караоке открыто.
Preparing karaoke…|Готовим караоке…
Retry|Повторить
Could not open the player. Retry.|Не удалось открыть плеер. Повторите попытку.
Edit lyrics|Исправить текст
Save lyrics|Сохранить текст
Restore original|Вернуть исходный текст
Correct the words in each line. The timing of unchanged words stays in place.|Исправьте слова в строках. Время неизменённых слов сохранится.
Finish the round or recording before editing.|Перед редактированием завершите раунд или запись.
Lyrics saved|Текст сохранён
Changes last until Lumen closes.|Изменения действуют до закрытия Lumen.
Use the library player to save corrections.|Чтобы сохранить правки, откройте песню через библиотеку.
for Windows|для Windows
Minimize|Свернуть
Close|Закрыть
Preparing tools…|Подготовка…
Media & karaoke studio|Аудио и караоке
Setup needed|Требуется настройка
♫ Karaoke library|♫ Библиотека караоке
Audio file|Аудиофайл
Paste a YouTube video or playlist URL|Ссылка на видео или плейлист YouTube
Clear|Очистить
Look up|Найти
Choose an audio file|Выбрать аудиофайл
MP3, WAV, FLAC, M4A, and similar|MP3, WAV, FLAC, M4A и другие
Video|Видео
Playlist|Плейлист
Download entire playlist|Скачать весь плейлист
Format|Формат
Quality|Качество
Best available|Лучшее
Audio output|Аудио
One file|Один файл
Stems|Дорожки
Karaoke|Караоке
Save location|Папка сохранения
Choose folder|Выбрать папку
Downloading|Загрузка
Starting|Запуск
Working|Обработка
Cancel|Отмена
Sing along|Петь с текстом
Open folder|Открыть папку
Only convert media you have the right to download or split.|Используйте материалы, которые вам разрешено скачивать и обрабатывать.
Stems saved to a new folder.|Дорожки сохранены в новой папке.
Saved to your folder.|Файл сохранён в выбранной папке.
Karaoke ready. Create synced lyrics from vocals.|Минусовка готова. Нажмите «Петь с текстом» для распознавания слов.
Recognizing lyrics locally… First run downloads Whisper.|Распознаём слова на компьютере. При первом запуске загрузится Whisper.
Sing along saved. Reopen the HTML file anytime.|Караоке сохранено. Чтобы открыть снова, запустите HTML-файл.
Conversion failed.|Ошибка конвертации.
Could not start converter tools.|Не удалось запустить конвертер.
LUMEN / SING ALONG|LUMEN / КАРАОКЕ
Sound & FX|Звук и эффекты
Key · semitones|Тональность в полутонах
Voice effect|Эффект голоса
Natural|Без эффекта
Robot|Робот
Chipmunk|Бурундук
Giant|Великан
Canyon echo|Эхо в каньоне
Tempo|Темп
Everyone follows your settings. Effects apply to live voices, mixes and clips. Voices stays clean.|Настройки действуют для всех. Эффекты слышны в эфире, миксе и клипе. Отдельная запись голосов остаётся чистой.
Background|Фон
Custom|Свой фон
Neon sunset|Неоновый закат
City rain|Ночной дождь
Eclipse|Затмение
Spotlights|Прожекторы
Ocean|Океан
Embers|Искры
Retro grid|Ретро-сетка
Soft lights|Огни города
Accurate lyrics · Turbo (1.6 GB once)|Точный текст · Turbo (1,6 ГБ один раз)
Yellow lines may contain errors. Listen before correcting.|В жёлтых строках возможны ошибки. Прослушайте их перед правкой.
Play next song automatically|Автоматически включать следующую песню
Next uncertain line|К следующей спорной строке
Aurora|Сияние
Starlight|Звёзды
Still|Статика
Photo or video|Фото или видео
Change background|Изменить фон
Unsupported file · Retry|Формат не поддерживается · Повторить
Solo|Соло
Duet|Дуэт
Trio|Трио
4 singers|4 участника
5 singers|5 участников
6 singers|6 участников
Party|Комната
Library|Библиотека
Press play to begin|Нажмите ▶ для старта
Paused|Пауза
Play again|Сыграть снова
Pitch challenge|Соревнование
Finish round|Завершить раунд
● Record|● Запись
■ Stop recording|■ Остановить запись
Guide vocals|Вокал
Export MP4|Экспорт MP4
Rendering…|Создаём видео…
Lyrics earlier|Текст раньше
Lyrics later|Текст позже
Full screen|На весь экран
Vocal parts|Вокальные партии
Singers|Участники
Group voices|По голосам
Auto arrange|Авторазметка
Done|Готово
Join|Объединить
Split|Разделить
Changing mode or Auto arrange resets parts. Pick a singer or Together. Split a section at any line or join it to the previous one.|Смена режима или авторазметка сбросит партии. Выберите участника или «Вместе». Можно разделить партию на любой строке или объединить с предыдущей.
Choose two or more singers and use a newly generated song.|Выберите минимум двух участников и заново подготовленную песню.
Too few voiced phrases to group.|Для группировки мало вокальных фраз.
Estimated by timbre. Review each change before singing.|Партии подобраны по тембру. Проверьте переходы перед началом.
Your takes|Ваши записи
Save the versions you want before leaving this page.|Сохраните нужные записи до выхода со страницы.
Press Record to start a take.|Нажмите «Запись», чтобы начать.
Save MP3|Сохранить MP3
Converting…|Конвертация…
Discard|Удалить
Record a take|Записать выступление
Use headphones. Recording follows playback, including all live phone mics. Tell everyone before recording.|Наденьте наушники. Запись идёт вместе с песней и включает все активные микрофоны. Предупредите участников.
Record with computer mic|Включить микрофон компьютера
Phone mics only|Только микрофоны гостей
Create a video with all live mics. Ask everyone first.|Создать клип со всеми микрофонами. Сначала спросите участников.
Video unavailable. Recording audio only.|Клип недоступен. Записывается только звук.
Start a phone mic first.|Сначала включите микрофон гостя.
Start a live phone mic for each singer first.|Сначала включите микрофоны всех участников.
Stop recording before restarting the song.|Остановите запись перед повторным запуском.
Sing the highlighted part. Octaves count. Ranking uses average accuracy so longer solos don't decide the winner. Use headphones.|Пойте выделенную партию. Можно петь в другой октаве. Победу определяет средняя точность. Наденьте наушники.
A shared mic scores the same sound for everyone on Together lines. Phone mode gives each singer a separate input.|На общих строках один микрофон даёт всем одинаковый результат. В комнате у каждого свой микрофон.
Computer mic|Микрофон компьютера
Room singers|Участники комнаты
Wait for each guest to be ready with mic on, then use Party → Use joined singers.|Дождитесь готовности всех гостей с включёнными микрофонами и нажмите «Комната → Распределить партии».
Round results|Итоги раунда
No matching notes|Нет совпадений
No scored notes|Нет оценённых нот
Listen & save|Послушать и сохранить
Queue|Очередь
Karaoke library|Библиотека караоке
Open a song or build a queue. Save your takes before switching.|Выберите песню или составьте очередь. Перед переходом сохраните записи.
Random song|Случайная песня
Add another song to shuffle.|Для случайного выбора добавьте ещё одну песню.
Finish recording or the round first.|Сначала завершите запись или раунд.
Up next|Далее
Play next|Включить следующую
Skip first|Пропустить первую
Current|Сейчас
Open|Открыть
+ Queue|+ В очередь
Stop recording first.|Сначала остановите запись.
Party room|Комната
Blind|Вслепую
Together|Вместе
Blind · Only the backing plays. Together · Hear the other singers live. In both modes the host receives mic audio for scoring and can record it. Wear headphones.|Вслепую вы слышите только минусовку. В режиме «Вместе» слышны остальные участники. Ведущий получает звук для оценки и может записывать его в обоих режимах. Наденьте наушники.
Stop host mic|Отключить микрофон ведущего
Join with computer mic|Петь с компьютера
Copy invite|Скопировать приглашение
Copied|Скопировано
Finish the round before changing singers.|Перед сменой участников завершите раунд.
Choose Use joined singers to update the parts before playing.|Перед началом нажмите «Распределить партии».
Only share songs you have permission to share. Both room types share the current instrumental, lyrics and library titles. Local room · Song requests on your Wi-Fi. Use the computer microphone unless you supply a trusted certificate.|Делитесь песнями с разрешения правообладателей. Гостям доступны минусовка, текст и названия из библиотеки. В локальной комнате гости заказывают песни через Wi-Fi. Без доверенного сертификата используйте микрофон компьютера.
Start room|Локальная комната
Phone mics · Create a temporary HTTPS link with Cloudflare Quick Tunnel. Anyone with this QR can see song titles and join. Instrumental, lyrics, guest names, requests and live mic audio pass through Cloudflare. Stop the room to disconnect.|Для игры через интернет создаётся временная HTTPS-ссылка Cloudflare. Любой с QR-кодом видит названия песен и может войти. Через Cloudflare передаются минусовка, текст, имена, заявки и звук микрофонов. Для отключения закройте комнату.
Start online room|Создать онлайн-комнату
Connecting… First use downloads cloudflared|Подключаемся… При первом запуске загрузится cloudflared
Retry phone link|Повторить подключение
Sharing makes this instrumental and its lyrics available to everyone in the room.|После публикации все в комнате получат минусовку и текст песни.
Share this song|Поделиться песней
Stop room|Закрыть комнату
Temporary internet link · Keep this QR private. Start the mic on each phone.|Временная ссылка. Передавайте QR-код только друзьям. Включите микрофоны на телефонах.
Join on the same Wi-Fi. Start each mic on its phone.|Подключитесь к одной сети Wi-Fi. Включите микрофоны на телефонах.
Queue mode · Phone mics require a trusted HTTPS certificate. Use the computer mic for this room.|Для микрофонов гостей нужен доверенный сертификат HTTPS. Здесь можно заказывать песни. Пойте с компьютера.
Link unavailable. Stop this room and retry or start a local room.|Ссылка недоступна. Перезапустите комнату или создайте локальную.
Waiting for the HTTPS address to become reachable. This can take several minutes. Keep the room open.|Ожидаем доступности HTTPS-ссылки. Оставьте комнату открытой на несколько минут.
Use joined singers|Распределить партии
Waiting for guests|Ждём гостей
A guest has disconnected. Rejoin missing slots before starting a round.|Гость отключился. Дождитесь возвращения участников перед началом.
Six places are filled. Stop the host mic or ask one guest to leave.|Все шесть мест заняты. Отключите микрофон ведущего или освободите место.
LUMEN / PARTY|LUMEN / КОМНАТА
Connecting|Подключение
Finding your room…|Ищем комнату…
Join the stage|Выход на сцену
Your name|Ваше имя
Your color|Ваш цвет
Mint|Мятный
Rose|Розовый
Blue|Синий
Gold|Золотой
Violet|Фиолетовый
Lime|Салатовый
Join room|Войти
Waiting for your host|Ждём ведущего
Waiting for host|Ждём ведущего
Waiting for a song|Ждём песню
Tap to hear the song|Нажмите, чтобы услышать песню
Start mic|Включить микрофон
● Live · Stop mic|● В эфире · Выключить микрофон
The host can record your mic in both modes. Together shares it with other singers. Blind mutes live voices for everyone. Online rooms relay audio through Cloudflare. Use headphones.|Ведущий может записать ваш голос в обоих режимах. В режиме «Вместе» вас слышат другие. В режиме «Вслепую» голоса не слышны. Звук передаётся через Cloudflare. Наденьте наушники.
Other singers|Громкость участников
Request a song|Заказать песню
Songs|Песни
Add to queue|В очередь
Leave room|Выйти
Blind · voices off|Вслепую · без голосов
Together · live|Вместе · в эфире
Connected · choose a name and color|Подключено · выберите имя и цвет
Use an HTTPS room for the microphone|Микрофон доступен через HTTPS
● Host recording|● Ведущий ведёт запись
Host is switching songs or disconnected.|Ведущий меняет песню или отключился.
Added to queue|Добавлено в очередь
Room closed or full. Ask for a fresh link.|Комната закрыта или заполнена. Попросите новую ссылку.
Reconnecting… Tap Start mic after reconnecting.|Восстанавливаем связь… После подключения снова включите микрофон.
Buffering…|Загрузка…
Backing unavailable. Reconnect to the room.|Минусовка недоступна. Подключитесь ещё раз.
Tap to enable audio|Нажмите для включения звука
You left the room. Reload to rejoin.|Вы вышли из комнаты. Обновите страницу, чтобы вернуться.
`.trim().split("\n").map(line => line.trim().split("|")));
  function translate(value) {
    const t = value.trim().replace(/\s+/g, " ");
    if (strings.has(t)) return value.replace(value.trim(), strings.get(t));
    if (/^Saves (vocals|drums)/.test(t)) {
      const hint = t.includes("Demucs")
        ? "Сохраняются вокал, ударные, бас и остальное. При первом запуске загрузится Demucs."
        : "Сохраняются вокал и минусовка. Нажмите «Петь с текстом» для синхронизации слов.";
      return hint + (t.includes(" Uses your ") ? " Устройство — " + t.split(" Uses your ")[1] : "");
    }
    if (t.endsWith(" · Parts")) return (strings.get(t.split(" · ")[0]) || t.split(" · ")[0]) + " · Партии";
    return value.replace(/^Download entire playlist/,"Скачать весь плейлист")
      .replace(/^Separating stems on /,"Разделяем дорожки на ").replace(/ in (\d+)$/," через $1")
      .replace(/^Saved (.+) in the song folder\.$/,"Файл $1 сохранён в папке песни.")
      .replace(/^Convert to /,"Конвертировать в ").replace(/^Convert (\d+) videos to /,"Видео ($1) в ")
      .replace(/^Split into (\w+) stems/,"Разделить на дорожки $1").replace(/^Split karaoke /,"Создать караоке ")
      .replace(/^Download karaoke /,"Скачать караоке ").replace(/^Download (\w+) stems/,"Скачать дорожки $1")
      .replace(/^Takes · /,"Записи · ").replace(/^Take (\d+) · Voices/,"Запись $1 · Голоса")
      .replace(/^Take (\d+) · Mix/,"Запись $1 · Микс").replace(/^Take (\d+) · Clip/,"Запись $1 · Клип")
      .replace(/^Save (WEBM|OGG|M4A|MP4)/,"Сохранить $1").replace(/^Vocals in (\d+) s/,"Вступление через $1 с")
      .replace(/^Playing · (\d+) s/,"Играет · $1 с").replace(/^Singer (\d+)/,"Участник $1")
      .replace(/^Top accuracy · /,"Лучший результат · ").replace(/^Results · accuracy/,"Результаты · точность")
      .replace(/^Connected · /,"Подключено · ").replace(/ · Your turn$/," · Ваш выход")
      .replace(/^Together · /,"Вместе · ").replace(/^Blind · /,"Вслепую · ")
      .replace(/ · Hosting$/," · Ведущий").replaceAll(" · Mic on"," · Микрофон вкл.")
      .replaceAll(" · Mic off"," · Микрофон выкл.").replaceAll(" · Ready"," · Готов")
      .replaceAll(" · Loading"," · Загрузка").replace(/(\d+) queued$/,"В очереди $1")
      .replaceAll(" pts"," очк.").replace("Best combo","Лучшая серия")
      .replace(" · Miss ×"," · Мимо ×").replace(" · Good ×"," · Хорошо ×")
      .replace(" · Great ×"," · Отлично ×").replace(" · Perfect ×"," · Идеально ×");
  }
  const originals = new WeakMap();
  function update(node) {
    if (node.nodeType === 3) {
      if (!node.parentElement || !node.data.trim() || node.parentElement.closest(
        "style,script,title,h1:not(#lobby h1),.phrase,#phrase,#track,#next,#songs,#editor p,#title,#filePath,#fileName,#subtitle,#folderLabel,#filename,[translate=no]"
      )) return;
      const original = originals.get(node) ?? node.data;
      const result = ru ? translate(original) : original;
      if (result !== node.data) {
        originals.set(node, original);
        node.data = result;
      }
      return;
    }
    if (node.nodeType !== 1 || node.matches("style,script,svg")) return;
    for (const attr of ["placeholder","title","aria-label"]) {
      if (!node.hasAttribute(attr)) continue;
      const key = "data-en-" + attr;
      if (!node.hasAttribute(key)) node.setAttribute(key,node.getAttribute(attr));
      const text = node.getAttribute(key);
      node.setAttribute(attr, ru ? translate(text) : text);
    }
    node.childNodes.forEach(update);
  }
  function apply() {
    document.documentElement.lang = ru ? "ru" : "en";
    button.textContent = ru ? "EN" : "RU";
    update(document.body);
  }
  window.lumenLanguage = language => {
    ru = language === "ru";
    try { localStorage.setItem("lumen.lang", ru ? "ru" : "en"); } catch {}
    apply();
  };
  button.onclick = () => {
    window.lumenLanguage(ru ? "en" : "ru");
    if (document.getElementById("goBtn")) window.pywebview?.api?.set_language?.(document.documentElement.lang);
  };
  apply();
  new MutationObserver(changes => {
    for (const change of changes) change.addedNodes.forEach(update);
  }).observe(document.body, {childList:true,subtree:true});
})();
