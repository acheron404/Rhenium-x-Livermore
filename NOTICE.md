# Компоненты и исходники

Код проекта распространяется с текстом GPL-3.0 в LICENSE. Исходники соответствующей версии приложены к релизу Studio-Source.zip.

- DragonFF / gtaLib, © Parik и авторы [DragonFF](https://github.com/Parik27/DragonFF/tree/d17450e7b694044b3c23232f3d5300f9d5e2732a), GPL-3.0. Используются автономные Python-модули без Blender и bpy. В core/gtaLib/dff.py для Rhenium изменён расчёт максимума весов одной вершины и исключена повторная запись списка mat_split поверх создаваемого Bin Mesh PLG. Добавлены пустые файлы инициализации пакетов. Заголовки оригинала и условия PyFFI оставлены в соответствующих файлах.
- [Three.js](https://github.com/mrdoob/three.js), включая Controls и загрузчики из examples. Условия MIT в notices/three.txt.
- [Bouncy Castle](https://www.bouncycastle.org/), условия в notices/bouncycastle.txt. [Chaquopy](https://github.com/chaquo/chaquopy) 16.1, Android Gradle Plugin, CPython 3.11.
- [pywebview](https://github.com/r0x0r/pywebview) 6.2.1, notices/pywebview.txt. Для Windows используются Microsoft Edge WebView2, PyInstaller и cryptography.
- Сервер использует FastAPI, Uvicorn, SQLite, Python cryptography и Telegram Bot API. Сборка ресурсов использует esbuild и resvg. Их зависимости задаются отдельно менеджерами пакетов.
- Знак Pulse из локальной копии ресурсов Pulse Network Portal и цвета темы Crimson Night предоставлены владельцем проекта. LiverMore использует заменяемую букву L. Права на бренды и на любые импортированные пользователями игровые ресурсы этим комплектом не передаются.
- Для публикации передавайте соответствующий исходный код, лицензии, уведомления и инструкции по сборке вместе с бинарными файлами. Секреты VPS и файл подписи Android к исходникам не относятся.

