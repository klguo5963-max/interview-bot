@echo off
set /p sid=请输入 session_id:
curl -X POST http://localhost:8000/api/interview/answer -H "Content-Type: application/json" -d "{"""session_id""":""""%sid%"""","""answer""":"""并发编程用threading、multiprocessing、asyncio，GIL限制了多线程CPU效率"""}"
pause
