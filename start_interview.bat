@echo off
echo 正在连接面试服务...
echo 看到 "awaiting_answer" 后，另开一个终端运行 answer_interview.bat
echo 并把 session_id 填进去
echo.
curl -N -X POST http://localhost:8000/api/interview/start -H "Content-Type: application/json" -d "{"""resume""":"""3年Python后端开发，熟悉Django、Redis""","""jd""":"""招聘Python后端开发工程师""","""num_questions""":1}"
pause
