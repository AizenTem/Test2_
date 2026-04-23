import os
import shutil
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

import data

app = FastAPI()

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "users_images"
UPLOAD_DIR.mkdir(exist_ok=True)

app.add_middleware(SessionMiddleware, secret_key="KioPlKioPlKioPlkiopl")

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/users_images", StaticFiles(directory=str(UPLOAD_DIR)), name="users_images")

data.create_tables()
data.create_tables_messenger()


def current_user(request: Request):
    return request.session.get("user")


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    if current_user(request):
        return RedirectResponse(url="/success", status_code=303)
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request, error: str = ""):
    if current_user(request):
        return RedirectResponse(url="/success", status_code=303)
    return templates.TemplateResponse("registr.html", {"request": request, "error": error})


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str = ""):
    if current_user(request):
        return RedirectResponse(url="/success", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request, "error": error})


@app.post("/add_user")
def create_user(request: Request, name: str = Form(...), password: str = Form(...)):
    if current_user(request):
        return RedirectResponse(url="/success", status_code=303)

    name = name.strip()
    password = password.strip()

    if not name or not password:
        return RedirectResponse(url="/register?error=Имя или пароль не может быть пустым", status_code=303)

    if data.check_users(name):
        return RedirectResponse(url="/register?error=Пользователь уже существует", status_code=303)

    data.add_user(name, password)
    request.session["user"] = name
    return RedirectResponse(url="/success", status_code=303)


@app.post("/logins")
def login(request: Request, name: str = Form(...), password: str = Form(...)):
    name = name.strip()
    password = password.strip()

    if data.check(name, password):
        request.session["user"] = name
        return RedirectResponse(url="/success", status_code=303)

    return RedirectResponse(url="/login?error=Неверное имя или пароль", status_code=303)


@app.get("/success", response_class=HTMLResponse)
def success_page(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    user_folder = UPLOAD_DIR / user
    photos = []
    if user_folder.exists():
        for filename in os.listdir(user_folder):
            photos.append(f"/users_images/{user}/{filename}")

    return templates.TemplateResponse(
        "mypage.html",
        {"request": request, "user": user, "photos": photos},
    )


@app.post("/upload_photo")
def upload_photo(request: Request, file: UploadFile = File(...)):
    user = current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    if not file.filename:
        return RedirectResponse(url="/success", status_code=303)

    allowed = {
        "image/jpeg",
        "image/png",
        "image/gif",
        "image/jpg",
        "image/webp",
        "image/svg+xml",
    }
    if file.content_type not in allowed:
        return RedirectResponse(url="/success", status_code=303)

    user_folder = UPLOAD_DIR / user
    user_folder.mkdir(parents=True, exist_ok=True)

    safe_name = os.path.basename(file.filename)
    file_path = user_folder / safe_name

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    data.add_photo(user, str(file_path))
    return RedirectResponse(url="/success", status_code=303)


@app.post("/delete_photo")
def delete_photo(request: Request, photo: str = Form(...)):
    user = current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    target_file = os.path.normpath(photo.lstrip("/"))
    user_folder = os.path.normpath(os.path.join("users_images", user))

    if not target_file.startswith(user_folder + os.sep):
        return RedirectResponse(url="/success", status_code=303)

    data.delete_photo(target_file)

    if os.path.exists(target_file):
        os.remove(target_file)

    return RedirectResponse(url="/success", status_code=303)


@app.get("/logout")
def logout(request: Request):
    request.session.pop("user", None)
    return RedirectResponse(url="/", status_code=303)


@app.get("/message", response_class=HTMLResponse)
def messages_page(request: Request, recipient: str = ""):
    me = current_user(request)
    if not me:
        return RedirectResponse(url="/login", status_code=303)

    recipient = recipient.strip()
    history = data.get_chat_history(me, recipient) if recipient else []
    dialogs = data.get_dialog(me)

    return templates.TemplateResponse(
        "message.html",
        {
            "request": request,
            "user": me,
            "recipient": recipient,
            "history": history,
            "dialogs": dialogs,
        },
    )


@app.post("/start_chat")
def start_chat(request: Request, contact_name: str = Form(...)):
    me = current_user(request)
    if not me:
        return RedirectResponse(url="/login", status_code=303)

    contact_name = contact_name.strip()

    if not contact_name:
        return HTMLResponse(content="Введите имя пользователя!", status_code=400)

    if contact_name == me:
        return HTMLResponse(content="Нельзя создать чат с самим собой!", status_code=400)

    if data.check_users(contact_name):
        data.create_chats(me, contact_name)
        return RedirectResponse(url=f"/message?recipient={contact_name}", status_code=303)

    return HTMLResponse(content=f"Пользователь {contact_name} не найден", status_code=404)


@app.post("/send_message")
def send_message(request: Request, text: str = Form(...), recipient: str = Form(...)):
    me = current_user(request)
    if not me:
        return RedirectResponse(url="/login", status_code=303)

    recipient = recipient.strip()
    text = text.strip()

    if not recipient or recipient == "Выберите собеседника" or not text:
        return RedirectResponse(url="/message", status_code=303)

    data.create_chats(me, recipient)
    data.send_private_message(me, recipient, text)

    return RedirectResponse(url=f"/message?recipient={recipient}", status_code=303)


@app.post("/delete_chat")
def delete_chat(request: Request, recipient: str = Form(...)):
    me = current_user(request)
    if not me:
        return RedirectResponse(url="/login", status_code=303)

    recipient = recipient.strip()
    if recipient and data.chat_exists(me, recipient):
        data.delete_dialog(me, recipient)

    return RedirectResponse(url="/message", status_code=303)


@app.post("/delete_message")
def delete_message(request: Request, message_id: int = Form(...), recipient: str = Form(...)):
    me = current_user(request)
    if not me:
        return RedirectResponse(url="/login", status_code=303)

    data.delete_message(message_id, me)
    return RedirectResponse(url=f"/message?recipient={recipient}", status_code=303)


@app.post("/edit_message")
def edit_message(
    request: Request,
    message_id: int = Form(...),
    new_text: str = Form(...),
    recipient: str = Form(...),
):
    me = current_user(request)
    if not me:
        return RedirectResponse(url="/login", status_code=303)

    new_text = new_text.strip()
    recipient = recipient.strip()

    if not new_text:
        return RedirectResponse(url=f"/message?recipient={recipient}", status_code=303)

    data.edit_message(message_id, me, new_text)
    return RedirectResponse(url=f"/message?recipient={recipient}", status_code=303)