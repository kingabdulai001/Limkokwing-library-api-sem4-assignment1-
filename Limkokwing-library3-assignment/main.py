import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from typing import Optional
from urllib.parse import urlparse, parse_qs

BOOKS: dict[str, dict] = {
    "b00k1": {"id": "b00k1", "title": "Clean Code",
             "author": "Robert C. Martin", "category": "Programming", "available": True},
    "b00k2": {"id": "b00k2", "title": "The Pragmatic Programmer",
             "author": "David Thomas", "category": "Programming", "available": True},
    "b00k3": {"id": "b00k3", "title": "Atomic Habits",
             "author": "James Clear", "category": "Self-Help", "available": True},
    "b00k4": {"id": "b00k4", "title": "Deep Work",
             "author": "Cal Newport", "category": "Productivity", "available": True},
    "b00k5": {"id": "b00k5", "title": "Introduction to Algorithms",
             "author": "Cormen et al.", "category": "Programming", "available": False},
}

BORROWS: dict[str, dict] = {}

USERS: dict[str, dict] = {
    "u001": {"id": "u001", "name": "Aminata Sesay",  "email": "aminata@amin.edu.sl"},
    "u002": {"id": "u002", "name": "Mohamed Kamara", "email": "mohamed@med.edu.sl"},
    "u003": {"id": "u003", "name": "Fatima Bangura", "email": "fatima@fat.edu.sl"},
}

FINE_PER_DAY: float = 1.00

async def search_books(title: str = "", author: str = "",
                       category: str = "") -> dict:
    """Return books matching the given filters."""
    await asyncio.sleep(0)
    results = list(BOOKS.values())
    if title:
        results = [b for b in results if title.lower() in b["title"].lower()]
    if author:
        results = [b for b in results if author.lower() in b["author"].lower()]
    if category:
        results = [b for b in results if category.lower() in b["category"].lower()]
    return {"total": len(results), "books": results}


async def borrow_book(user_id: str, book_id: str) -> tuple[dict, int]:
    """Borrow a book for a user. Returns (response_dict, http_status_code)."""
    await asyncio.sleep(0)

    if user_id not in USERS:
        return {"error": f"User '{user_id}' not found"}, 404

    book: Optional[dict] = BOOKS.get(book_id)
    if not book:
        return {"error": f"Book '{book_id}' not found"}, 404

    if not book["available"]:
        return {"error": f"'{book['title']}' is currently unavailable"}, 409

    borrow_id   = str(uuid.uuid4())[:8]
    borrow_date = datetime.now(timezone.utc).replace(tzinfo=None)
    due_date    = borrow_date + timedelta(days=14)

    BORROWS[borrow_id] = {
        "borrow_id":   borrow_id,
        "user_id":     user_id,
        "book_id":     book_id,
        "book_title":  book["title"],
        "borrow_date": borrow_date.isoformat(),
        "due_date":    due_date.isoformat(),
        "returned":    False,
    }
    BOOKS[book_id]["available"] = False

    return {
        "message":   "Book borrowed successfully",
        "borrow_id": borrow_id,
        "due_date":  due_date.isoformat(),
    }, 201


async def return_book(borrow_id: str) -> tuple[dict, int]:
    """Return a borrowed book and calculate any overdue fine."""
    await asyncio.sleep(0)

    record: Optional[dict] = BORROWS.get(borrow_id)
    if not record:
        return {"error": f"Borrow record '{borrow_id}' not found"}, 404

    if record["returned"]:
        return {"error": "This book has already been returned"}, 409

    due_date = datetime.fromisoformat(record["due_date"])
    now      = datetime.now(timezone.utc).replace(tzinfo=None)
    fine     = 0.0
    if now > due_date:
        fine = round((now - due_date).days * FINE_PER_DAY, 2)

    record["returned"]    = True
    record["return_date"] = now.isoformat()
    record["fine_usd"]    = fine
    BOOKS[record["book_id"]]["available"] = True

    return {"message": "Book returned successfully",
            "borrow_id": borrow_id, "fine_usd": fine}, 200


async def list_overdue() -> dict:
    """Return all unreturned books past their due date with fines."""
    await asyncio.sleep(0)
    now, rows = datetime.now(timezone.utc).replace(tzinfo=None), []
    for rec in BORROWS.values():
        if rec["returned"]:
            continue
        due = datetime.fromisoformat(rec["due_date"])
        if now > due:
            rows.append({**rec, "fine_usd": round((now - due).days * FINE_PER_DAY, 2)})
    return {"total_overdue": len(rows), "records": rows}


async def user_history(user_id: str) -> tuple[dict, int]:
    """Return the full borrowing history for one user."""
    await asyncio.sleep(0)
    if user_id not in USERS:
        return {"error": f"User '{user_id}' not found"}, 404
    history = [r for r in BORROWS.values() if r["user_id"] == user_id]
    return {"user": USERS[user_id], "total": len(history), "history": history}, 200

class LibraryHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        print(f"  [{self.log_date_time_string()}] {format % args}")

    def _send(self, data: dict | list, status: int = 200):
        body = json.dumps(data, indent=2, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> Optional[dict]:
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return None
        try:
            return json.loads(self.rfile.read(length))
        except Exception:
            return None

    def _run(self, coro):
        return asyncio.get_event_loop().run_until_complete(coro)

    def do_GET(self):
        parsed = urlparse(self.path)
        path   = parsed.path.rstrip("/")
        params = parse_qs(parsed.query)
        def q(k): return params.get(k, [""])[0]

        if path == "/books":
            self._send(self._run(search_books(q("title"), q("author"), q("category"))))
        elif path == "/overdue":
            self._send(self._run(list_overdue()))
        elif path.startswith("/users/") and path.endswith("/history"):
            uid = path.split("/")[2]
            result, status = self._run(user_history(uid))
            self._send(result, status)
        else:
            self._send({"error": "Endpoint not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/")
        body = self._read_json()
        if body is None:
            self._send({"error": "Invalid or missing JSON body"}, 400)
            return

        if path == "/borrow":
            uid, bid = body.get("user_id", ""), body.get("book_id", "")
            if not uid or not bid:
                self._send({"error": "user_id and book_id are required"}, 400)
                return
            result, status = self._run(borrow_book(uid, bid))
            self._send(result, status)

        elif path == "/return":
            borrow_id = body.get("borrow_id", "")
            if not borrow_id:
                self._send({"error": "borrow_id is required"}, 400)
                return
            result, status = self._run(return_book(borrow_id))
            self._send(result, status)

        else:
            self._send({"error": "Endpoint not found"}, 404)

async def simulate_concurrent_users() -> None:
    """Three students borrow and return books at the same time."""

    async def user_session(user_id: str, book_id: str, delay: float) -> None:
        await asyncio.sleep(delay)
        name  = USERS[user_id]["name"]
        title = BOOKS.get(book_id, {}).get("title", "Unknown")
        ts    = lambda: datetime.now(timezone.utc).replace(tzinfo=None).strftime("%H:%M:%S.%f")[:-3]

        print(f"  [{ts()}] {name} → borrowing '{title}' ...")
        result, status = await borrow_book(user_id, book_id)

        if status == 201:
            bid = result["borrow_id"]
            print(f"  [{ts()}] ✓ {name} borrowed '{title}' (borrow_id={bid})")
            await asyncio.sleep(0.05)
            ret, _ = await return_book(bid)
            print(f"  [{ts()}] ✓ {name} returned '{title}' | fine=${ret['fine_usd']:.2f}")
        else:
            print(f"  [{ts()}] ✗ {name}: {result['error']}")

    print("\n" + "═"*58)
    print("  CONCURRENT USER SIMULATION  (asyncio.gather)")
    print("═"*58)

    await asyncio.gather(
        user_session("u001", "b003", 0.00),
        user_session("u002", "b004", 0.01),
        user_session("u003", "b001", 0.02),
    )

    print("─"*58)
    print("  All sessions complete.")
    print("═"*58 + "\n")


def run_server(host: str = "localhost", port: int = 8080) -> None:
    HTTPServer((host, port), LibraryHandler).serve_forever()


async def main() -> None:
    await simulate_concurrent_users()

    Thread(target=run_server, daemon=True).start()

    print("  Endpoints:")
    print("    GET  /books?title=&author=&category=")
    print("    POST /borrow          { user_id, book_id }")
    print("    POST /return          { borrow_id }")
    print("    GET  /overdue")
    print("    GET  /users/{user_id}/history")
    print("\n  Server → http://localhost:8080  (Ctrl+C to stop)\n")

    try:
        await asyncio.Event().wait()
    except KeyboardInterrupt:
        print("\n  Server stopped.")


if __name__ == "__main__":
    asyncio.run(main())

