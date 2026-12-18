import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from pathlib import Path
from datetime import date

# Change this password before using the project in a real library.
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin123"

BASE_DIR = Path(__file__).resolve().parent
DB_DIR = BASE_DIR / "Database"
DB_DIR.mkdir(exist_ok=True)
DB_PATH = DB_DIR / "library.db"


class LibraryApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Library Management System")
        self.root.geometry("1180x740")
        self.root.minsize(950, 600)
        self.db = sqlite3.connect(DB_PATH)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.create_tables()
        self.is_admin = False
        self.book_map = {}
        self.style()
        self.build_ui()
        self.refresh_all()
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def create_tables(self):
        # Existing tables are retained; these CREATE statements do not erase old records.
        with self.db:
            self.db.executescript("""
            CREATE TABLE IF NOT EXISTS books(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL, author TEXT NOT NULL,
                publisher TEXT DEFAULT '', category TEXT DEFAULT '',
                price REAL NOT NULL DEFAULT 0 CHECK(price>=0),
                total_copies INTEGER NOT NULL CHECK(total_copies>=0),
                available_copies INTEGER NOT NULL CHECK(available_copies BETWEEN 0 AND total_copies)
            );
            CREATE TABLE IF NOT EXISTS students(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, roll_number TEXT NOT NULL UNIQUE,
                course TEXT DEFAULT '', phone TEXT DEFAULT '', email TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS issue_records(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL REFERENCES books(id),
                student_id INTEGER NOT NULL REFERENCES students(id),
                issue_date TEXT NOT NULL, due_date TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Issued' CHECK(status IN ('Issued','Returned'))
            );
            CREATE TABLE IF NOT EXISTS return_records(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                issue_id INTEGER NOT NULL UNIQUE REFERENCES issue_records(id),
                return_date TEXT NOT NULL, remarks TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS borrow_requests(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL REFERENCES books(id),
                name TEXT NOT NULL, roll_number TEXT NOT NULL, phone TEXT DEFAULT '',
                request_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending'
            );
            CREATE TABLE IF NOT EXISTS return_requests(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                issue_id INTEGER NOT NULL REFERENCES issue_records(id),
                name TEXT NOT NULL, roll_number TEXT NOT NULL,
                request_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending'
            );
            """)

    def style(self):
        s = ttk.Style()
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("Title.TLabel", font=("Segoe UI", 20, "bold"))
        s.configure("Treeview", rowheight=27)
        s.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

    def tree(self, parent, columns, headings, widths):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        view = ttk.Treeview(frame, columns=columns, show="headings")
        for col, heading in zip(columns, headings):
            view.heading(col, text=heading)
            view.column(col, width=widths.get(col, 120), anchor="center")
        sy = ttk.Scrollbar(frame, orient="vertical", command=view.yview)
        sx = ttk.Scrollbar(frame, orient="horizontal", command=view.xview)
        view.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        view.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return view

    def build_ui(self):
        header = ttk.Frame(self.root, padding=14)
        header.pack(fill="x")
        ttk.Label(header, text="📚 Library Management System",
                  style="Title.TLabel").pack(side="left")
        self.role_label = ttk.Label(header, text="Public User — View & Request")
        self.role_label.pack(side="left", padx=22)
        self.admin_button = ttk.Button(header, text="Admin Login",
                                       command=self.admin_login)
        self.admin_button.pack(side="right")
        self.logout_button = ttk.Button(header, text="Admin Logout",
                                        command=self.admin_logout)
        self.logout_button.pack(side="right", padx=6)
        self.logout_button.pack_forget()

        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self.catalog_tab = ttk.Frame(self.tabs, padding=10)
        self.borrow_tab = ttk.Frame(self.tabs, padding=10)
        self.mybooks_tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(self.catalog_tab, text="Book Catalogue")
        self.tabs.add(self.borrow_tab, text="Borrow a Book")
        self.tabs.add(self.mybooks_tab, text="My Books / Return")

        self.build_catalog()
        self.build_borrow()
        self.build_mybooks()
        self.admin_tabs = None

    def build_catalog(self):
        ttk.Label(self.catalog_tab, text="Available Library Books",
                  font=("Segoe UI", 14, "bold")).pack(anchor="w")
        bar = ttk.Frame(self.catalog_tab)
        bar.pack(fill="x", pady=8)
        ttk.Label(bar, text="Search title, author or category:").pack(side="left")
        self.catalog_search = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.catalog_search, width=38)
        entry.pack(side="left", padx=7)
        entry.bind("<KeyRelease>", lambda _e: self.refresh_catalog())
        ttk.Button(bar, text="Show All",
                   command=lambda: (self.catalog_search.set(""), self.refresh_catalog())).pack(side="left")
        self.catalog_tree = self.tree(
            self.catalog_tab,
            ("id", "title", "author", "publisher", "category", "available"),
            ("Book ID", "Title", "Author", "Publisher", "Category", "Available Copies"),
            {"id": 65, "title": 230, "author": 170, "publisher": 160,
             "category": 130, "available": 120})
        ttk.Label(self.catalog_tab,
                  text="Select a book and open 'Borrow a Book' to submit a request.",
                  foreground="#245b8f").pack(anchor="w", pady=7)

    def build_borrow(self):
        box = ttk.LabelFrame(self.borrow_tab, text="Borrow Request", padding=16)
        box.pack(fill="x", anchor="n")
        self.borrow_vars = {k: tk.StringVar() for k in
                            ("book", "name", "roll", "phone")}
        fields = [
            ("Select available book", "book"),
            ("Your full name", "name"),
            ("Roll number / Student ID", "roll"),
            ("Phone number", "phone"),
        ]
        for row, (label, key) in enumerate(fields):
            ttk.Label(box, text=label).grid(row=row, column=0, sticky="w", padx=6, pady=7)
            if key == "book":
                self.borrow_combo = ttk.Combobox(
                    box, textvariable=self.borrow_vars[key], state="readonly", width=65)
                self.borrow_combo.grid(row=row, column=1, sticky="ew", padx=6, pady=7)
            else:
                ttk.Entry(box, textvariable=self.borrow_vars[key], width=55).grid(
                    row=row, column=1, sticky="ew", padx=6, pady=7)
        box.columnconfigure(1, weight=1)
        ttk.Button(box, text="Submit Borrow Request",
                   command=self.submit_borrow_request).grid(
                       row=4, column=1, sticky="w", padx=6, pady=12)
        ttk.Label(self.borrow_tab,
                  text="Your request will be sent to the librarian. The book is issued only after admin approval.",
                  wraplength=850).pack(anchor="w", pady=12)

    def build_mybooks(self):
        box = ttk.LabelFrame(self.mybooks_tab, text="Find your borrowed books", padding=12)
        box.pack(fill="x", pady=(0, 10))
        self.my_roll = tk.StringVar()
        ttk.Label(box, text="Enter your roll number:").pack(side="left")
        ttk.Entry(box, textvariable=self.my_roll, width=28).pack(side="left", padx=7)
        ttk.Button(box, text="Show My Books", command=self.show_my_books).pack(side="left")
        ttk.Button(box, text="Request Return", command=self.submit_return_request).pack(side="left", padx=7)
        self.my_books_tree = self.tree(
            self.mybooks_tab, ("issue", "book", "issue_date", "due", "status"),
            ("Issue ID", "Book", "Issue Date", "Due Date", "Status"),
            {"issue": 80, "book": 280, "issue_date": 140, "due": 140, "status": 110})
        ttk.Label(self.mybooks_tab,
                  text="Select an issued book and click Request Return. The librarian will confirm the return.",
                  wraplength=850).pack(anchor="w", pady=7)

    def admin_login(self):
        username = simpledialog.askstring("Admin Login", "Admin username:", parent=self.root)
        if username is None:
            return
        password = simpledialog.askstring("Admin Login", "Admin password:",
                                          show="*", parent=self.root)
        if password is None:
            return
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            self.is_admin = True
            self.role_label.config(text="Administrator — Full Control")
            self.admin_button.pack_forget()
            self.logout_button.pack(side="right", padx=6)
            self.build_admin_tabs()
            messagebox.showinfo("Login successful",
                                "Admin access enabled.\nChange the default password in the Python file.")
        else:
            messagebox.showerror("Login failed", "Incorrect username or password.")

    def admin_logout(self):
        self.is_admin = False
        if self.admin_tabs is not None:
            self.tabs.forget(self.admin_tabs)
            self.admin_tabs.destroy()
            self.admin_tabs = None
        self.logout_button.pack_forget()
        self.admin_button.pack(side="right")
        self.role_label.config(text="Public User — View & Request")
        self.tabs.select(self.catalog_tab)

    def build_admin_tabs(self):
        self.admin_tabs = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.admin_tabs, text="ADMIN PANEL")
        admin_nb = ttk.Notebook(self.admin_tabs)
        admin_nb.pack(fill="both", expand=True)
        self.admin_books_tab = ttk.Frame(admin_nb, padding=8)
        self.admin_students_tab = ttk.Frame(admin_nb, padding=8)
        self.admin_requests_tab = ttk.Frame(admin_nb, padding=8)
        self.admin_records_tab = ttk.Frame(admin_nb, padding=8)
        admin_nb.add(self.admin_books_tab, text="Manage Books")
        admin_nb.add(self.admin_students_tab, text="Manage Students")
        admin_nb.add(self.admin_requests_tab, text="Requests")
        admin_nb.add(self.admin_records_tab, text="Issue History")
        self.build_admin_books()
        self.build_admin_students()
        self.build_admin_requests()
        self.build_admin_records()
        self.refresh_admin()

    def build_admin_books(self):
        form = ttk.LabelFrame(self.admin_books_tab, text="Book Details", padding=8)
        form.pack(fill="x", pady=(0, 8))
        self.book_vars = {k: tk.StringVar(value=("0" if k == "price" else "1" if k == "copies" else ""))
                          for k in ("title", "author", "publisher", "category", "price", "copies")}
        fields = [("Title", "title"), ("Author", "author"), ("Publisher", "publisher"),
                  ("Category", "category"), ("Price", "price"), ("Total Copies", "copies")]
        for i, (label, key) in enumerate(fields):
            r, c = divmod(i, 3)
            ttk.Label(form, text=label).grid(row=r*2, column=c, sticky="w", padx=4)
            ttk.Entry(form, textvariable=self.book_vars[key]).grid(
                row=r*2+1, column=c, sticky="ew", padx=4, pady=3)
            form.columnconfigure(c, weight=1)
        actions = ttk.Frame(form)
        actions.grid(row=4, column=0, columnspan=3, sticky="w")
        for label, command in (("Add Book", self.add_book),
                               ("Update Selected", self.update_book),
                               ("Delete Selected", self.delete_book),
                               ("Clear", self.clear_book)):
            ttk.Button(actions, text=label, command=command).pack(side="left", padx=3)
        self.admin_book_tree = self.tree(
            self.admin_books_tab, ("id", "title", "author", "publisher", "category", "price", "total", "available"),
            ("ID", "Title", "Author", "Publisher", "Category", "Price", "Total", "Available"),
            {"id": 45, "title": 170, "author": 120, "publisher": 110,
             "category": 100, "price": 70, "total": 65, "available": 75})
        self.admin_book_tree.bind("<<TreeviewSelect>>", self.pick_book)

    def build_admin_students(self):
        form = ttk.LabelFrame(self.admin_students_tab, text="Student Details", padding=8)
        form.pack(fill="x", pady=(0, 8))
        self.student_vars = {k: tk.StringVar() for k in ("name", "roll", "course", "phone", "email")}
        fields = [("Name", "name"), ("Roll Number", "roll"), ("Course", "course"),
                  ("Phone", "phone"), ("Email", "email")]
        for i, (label, key) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=0, column=i, sticky="w", padx=3)
            ttk.Entry(form, textvariable=self.student_vars[key], width=18).grid(
                row=1, column=i, padx=3, pady=4)
        actions = ttk.Frame(form)
        actions.grid(row=2, column=0, columnspan=5, sticky="w")
        for label, command in (("Add Student", self.add_student),
                               ("Update Selected", self.update_student),
                               ("Delete Selected", self.delete_student),
                               ("Clear", self.clear_student)):
            ttk.Button(actions, text=label, command=command).pack(side="left", padx=3)
        self.admin_student_tree = self.tree(
            self.admin_students_tab, ("id", "name", "roll", "course", "phone", "email"),
            ("ID", "Name", "Roll Number", "Course", "Phone", "Email"),
            {"id": 45, "name": 160, "roll": 120, "course": 110, "phone": 120, "email": 180})
        self.admin_student_tree.bind("<<TreeviewSelect>>", self.pick_student)

    def build_admin_requests(self):
        ttk.Label(self.admin_requests_tab, text="Pending Borrow Requests",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.borrow_requests_tree = self.tree(
            self.admin_requests_tab,
            ("id", "book", "name", "roll", "phone", "date", "status"),
            ("Request ID", "Book", "Name", "Roll No.", "Phone", "Date", "Status"),
            {"id": 75, "book": 180, "name": 140, "roll": 110, "phone": 110, "date": 100, "status": 90})
        row = ttk.Frame(self.admin_requests_tab)
        row.pack(fill="x", pady=5)
        ttk.Button(row, text="Approve Borrow", command=self.approve_borrow).pack(side="left", padx=3)
        ttk.Button(row, text="Reject Borrow", command=self.reject_borrow).pack(side="left", padx=3)
        ttk.Separator(self.admin_requests_tab).pack(fill="x", pady=8)
        ttk.Label(self.admin_requests_tab, text="Pending Return Requests",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w")
        self.return_requests_tree = self.tree(
            self.admin_requests_tab,
            ("id", "book", "name", "roll", "issue", "date", "status"),
            ("Request ID", "Book", "Name", "Roll No.", "Issue ID", "Date", "Status"),
            {"id": 75, "book": 180, "name": 140, "roll": 110, "issue": 80, "date": 100, "status": 90})
        row2 = ttk.Frame(self.admin_requests_tab)
        row2.pack(fill="x", pady=5)
        ttk.Button(row2, text="Approve Return", command=self.approve_return).pack(side="left", padx=3)
        ttk.Button(row2, text="Reject Return", command=self.reject_return).pack(side="left", padx=3)

    def build_admin_records(self):
        ttk.Button(self.admin_records_tab, text="Refresh",
                   command=self.refresh_admin).pack(anchor="e", pady=(0, 6))
        self.history_tree = self.tree(
            self.admin_records_tab,
            ("id", "book", "student", "roll", "issue", "due", "returned", "status"),
            ("Record ID", "Book", "Student", "Roll No.", "Issue Date", "Due Date", "Return Date", "Status"),
            {"id": 65, "book": 170, "student": 130, "roll": 90,
             "issue": 100, "due": 100, "returned": 100, "status": 90})

    # Public actions
    def refresh_catalog(self):
        self.catalog_tree.delete(*self.catalog_tree.get_children())
        p = f"%{self.catalog_search.get().strip()}%"
        rows = self.db.execute("""
            SELECT * FROM books
            WHERE title LIKE ? OR author LIKE ? OR publisher LIKE ? OR category LIKE ?
            ORDER BY title
        """, (p, p, p, p)).fetchall()
        for r in rows:
            self.catalog_tree.insert("", "end", values=(
                r["id"], r["title"], r["author"], r["publisher"],
                r["category"], r["available_copies"]))

    def refresh_borrow_choices(self):
        self.book_map = {}
        choices = []
        for r in self.db.execute(
                "SELECT id,title,author,available_copies FROM books WHERE available_copies>0 ORDER BY title"):
            label = f'{r["title"]} — {r["author"]} (Available: {r["available_copies"]})'
            self.book_map[label] = r["id"]
            choices.append(label)
        self.borrow_combo["values"] = choices
        if self.borrow_vars["book"].get() not in choices:
            self.borrow_vars["book"].set("")

    def submit_borrow_request(self):
        book_label = self.borrow_vars["book"].get()
        name = self.borrow_vars["name"].get().strip()
        roll = self.borrow_vars["roll"].get().strip()
        phone = self.borrow_vars["phone"].get().strip()
        if book_label not in self.book_map or not name or not roll:
            messagebox.showwarning("Required", "Choose a book and enter your name and roll number.")
            return
        with self.db:
            self.db.execute("""
                INSERT INTO borrow_requests(book_id,name,roll_number,phone,request_date,status)
                VALUES(?,?,?,?,?,'Pending')
            """, (self.book_map[book_label], name, roll, phone, date.today().isoformat()))
        for var in self.borrow_vars.values():
            var.set("")
        messagebox.showinfo("Request submitted",
                            "Your borrow request has been sent to the librarian for approval.")

    def show_my_books(self):
        roll = self.my_roll.get().strip()
        if not roll:
            messagebox.showwarning("Required", "Enter your roll number.")
            return
        self.my_books_tree.delete(*self.my_books_tree.get_children())
        rows = self.db.execute("""
            SELECT i.id,b.title,i.issue_date,i.due_date,i.status
            FROM issue_records i JOIN books b ON b.id=i.book_id
            JOIN students s ON s.id=i.student_id
            WHERE s.roll_number=? ORDER BY i.id DESC
        """, (roll,)).fetchall()
        for r in rows:
            self.my_books_tree.insert("", "end", values=(
                r["id"], r["title"], r["issue_date"], r["due_date"], r["status"]))
        if not rows:
            messagebox.showinfo("No records", "No borrowing records found for this roll number.")

    def submit_return_request(self):
        roll = self.my_roll.get().strip()
        selected = self.my_books_tree.selection()
        if not roll or not selected:
            messagebox.showwarning("Select", "Enter your roll number, show your books and select an issued book.")
            return
        values = self.my_books_tree.item(selected[0], "values")
        issue_id = int(values[0])
        row = self.db.execute("""
            SELECT s.name, i.status FROM issue_records i
            JOIN students s ON s.id=i.student_id
            WHERE i.id=? AND s.roll_number=?
        """, (issue_id, roll)).fetchone()
        if not row or row["status"] != "Issued":
            messagebox.showerror("Not available", "This is not an active issue record.")
            return
        pending = self.db.execute(
            "SELECT COUNT(*) FROM return_requests WHERE issue_id=? AND status='Pending'",
            (issue_id,)).fetchone()[0]
        if pending:
            messagebox.showinfo("Already requested", "A return request is already pending.")
            return
        with self.db:
            self.db.execute("""
                INSERT INTO return_requests(issue_id,name,roll_number,request_date,status)
                VALUES(?,?,?,?, 'Pending')
            """, (issue_id, row["name"], roll, date.today().isoformat()))
        messagebox.showinfo("Request submitted", "Your return request has been sent to the librarian.")

    # Admin book management
    def add_book(self):
        d = {k: v.get().strip() for k, v in self.book_vars.items()}
        try:
            price, copies = float(d["price"] or 0), int(d["copies"])
            if not d["title"] or not d["author"] or price < 0 or copies < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid", "Enter title, author, valid price and copies (at least 1).")
            return
        with self.db:
            self.db.execute("""
                INSERT INTO books(title,author,publisher,category,price,total_copies,available_copies)
                VALUES(?,?,?,?,?,?,?)
            """, (d["title"], d["author"], d["publisher"], d["category"], price, copies, copies))
        self.clear_book()
        self.refresh_all()
        messagebox.showinfo("Success", "Book added.")

    def pick_book(self, _event=None):
        selected = self.admin_book_tree.selection()
        if not selected:
            return
        v = self.admin_book_tree.item(selected[0], "values")
        self.selected_book_id = int(v[0])
        for key, value in zip(("title", "author", "publisher", "category", "price", "copies"),
                              (v[1], v[2], v[3], v[4], v[5], v[6])):
            self.book_vars[key].set(value)

    def clear_book(self):
        self.selected_book_id = None
        for k, var in self.book_vars.items():
            var.set("0" if k == "price" else "1" if k == "copies" else "")
        if self.admin_book_tree.selection():
            self.admin_book_tree.selection_remove(self.admin_book_tree.selection())

    def update_book(self):
        if not getattr(self, "selected_book_id", None):
            messagebox.showwarning("Select", "Select a book first.")
            return
        d = {k: v.get().strip() for k, v in self.book_vars.items()}
        try:
            price, total = float(d["price"] or 0), int(d["copies"])
            if not d["title"] or not d["author"] or price < 0 or total < 1:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid", "Enter valid book details.")
            return
        row = self.db.execute("SELECT total_copies,available_copies FROM books WHERE id=?",
                              (self.selected_book_id,)).fetchone()
        issued = row["total_copies"] - row["available_copies"]
        if total < issued:
            messagebox.showerror("Cannot update", f"{issued} copies are currently issued.")
            return
        with self.db:
            self.db.execute("""
                UPDATE books SET title=?,author=?,publisher=?,category=?,price=?,
                total_copies=?,available_copies=? WHERE id=?
            """, (d["title"], d["author"], d["publisher"], d["category"],
                  price, total, total-issued, self.selected_book_id))
        self.clear_book()
        self.refresh_all()
        messagebox.showinfo("Success", "Book updated.")

    def delete_book(self):
        if not getattr(self, "selected_book_id", None):
            messagebox.showwarning("Select", "Select a book first.")
            return
        bid = self.selected_book_id
        active = self.db.execute(
            "SELECT COUNT(*) FROM issue_records WHERE book_id=? AND status='Issued'", (bid,)).fetchone()[0]
        if active:
            messagebox.showerror("Cannot delete", "Return active copies before deleting this book.")
            return
        if not messagebox.askyesno("Confirm", "Delete this book and its request/history records?"):
            return
        with self.db:
            self.db.execute("DELETE FROM borrow_requests WHERE book_id=?", (bid,))
            self.db.execute("DELETE FROM return_requests WHERE issue_id IN (SELECT id FROM issue_records WHERE book_id=?)", (bid,))
            self.db.execute("DELETE FROM return_records WHERE issue_id IN (SELECT id FROM issue_records WHERE book_id=?)", (bid,))
            self.db.execute("DELETE FROM issue_records WHERE book_id=?", (bid,))
            self.db.execute("DELETE FROM books WHERE id=?", (bid,))
        self.clear_book()
        self.refresh_all()

    # Admin student management
    def pick_student(self, _event=None):
        selected = self.admin_student_tree.selection()
        if not selected:
            return
        v = self.admin_student_tree.item(selected[0], "values")
        self.selected_student_id = int(v[0])
        for key, value in zip(("name", "roll", "course", "phone", "email"), v[1:]):
            self.student_vars[key].set(value)

    def clear_student(self):
        self.selected_student_id = None
        for var in self.student_vars.values():
            var.set("")
        if self.admin_student_tree.selection():
            self.admin_student_tree.selection_remove(self.admin_student_tree.selection())

    def add_student(self):
        d = {k: v.get().strip() for k, v in self.student_vars.items()}
        if not d["name"] or not d["roll"]:
            messagebox.showwarning("Required", "Name and roll number are required.")
            return
        try:
            with self.db:
                self.db.execute("""
                    INSERT INTO students(name,roll_number,course,phone,email) VALUES(?,?,?,?,?)
                """, (d["name"], d["roll"], d["course"], d["phone"], d["email"]))
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate", "That roll number already exists.")
            return
        self.clear_student()
        self.refresh_admin()
        messagebox.showinfo("Success", "Student added.")

    def update_student(self):
        if not getattr(self, "selected_student_id", None):
            messagebox.showwarning("Select", "Select a student first.")
            return
        d = {k: v.get().strip() for k, v in self.student_vars.items()}
        if not d["name"] or not d["roll"]:
            messagebox.showwarning("Required", "Name and roll number are required.")
            return
        try:
            with self.db:
                self.db.execute("""
                    UPDATE students SET name=?,roll_number=?,course=?,phone=?,email=? WHERE id=?
                """, (d["name"], d["roll"], d["course"], d["phone"], d["email"],
                      self.selected_student_id))
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate", "That roll number is already used.")
            return
        self.clear_student()
        self.refresh_admin()

    def delete_student(self):
        if not getattr(self, "selected_student_id", None):
            messagebox.showwarning("Select", "Select a student first.")
            return
        n = self.db.execute("SELECT COUNT(*) FROM issue_records WHERE student_id=?",
                            (self.selected_student_id,)).fetchone()[0]
        if n:
            messagebox.showerror("Cannot delete", "This student has issue history, so the record is kept.")
            return
        if messagebox.askyesno("Confirm", "Delete this student?"):
            with self.db:
                self.db.execute("DELETE FROM students WHERE id=?", (self.selected_student_id,))
            self.clear_student()
            self.refresh_admin()

    # Admin approval workflows
    def approve_borrow(self):
        selected = self.borrow_requests_tree.selection()
        if not selected:
            messagebox.showwarning("Select", "Select a borrow request.")
            return
        request_id = int(self.borrow_requests_tree.item(selected[0], "values")[0])
        req = self.db.execute("SELECT * FROM borrow_requests WHERE id=?",
                              (request_id,)).fetchone()
        if not req or req["status"] != "Pending":
            return
        student = self.db.execute("SELECT id FROM students WHERE roll_number=?",
                                  (req["roll_number"],)).fetchone()
        try:
            with self.db:
                if student:
                    sid = student["id"]
                    self.db.execute("UPDATE students SET name=?,phone=? WHERE id=?",
                                    (req["name"], req["phone"], sid))
                else:
                    cur = self.db.execute("""
                        INSERT INTO students(name,roll_number,phone) VALUES(?,?,?)
                    """, (req["name"], req["roll_number"], req["phone"]))
                    sid = cur.lastrowid
                cur = self.db.execute("""
                    UPDATE books SET available_copies=available_copies-1
                    WHERE id=? AND available_copies>0
                """, (req["book_id"],))
                if cur.rowcount != 1:
                    raise ValueError("No copies of this book are currently available.")
                self.db.execute("""
                    INSERT INTO issue_records(book_id,student_id,issue_date,due_date,status)
                    VALUES(?,?,?,'','Issued')
                """, (req["book_id"], sid, date.today().isoformat()))
                self.db.execute("UPDATE borrow_requests SET status='Approved' WHERE id=?",
                                (request_id,))
        except (sqlite3.Error, ValueError) as ex:
            messagebox.showerror("Approval failed", str(ex))
            return
        self.refresh_all()
        messagebox.showinfo("Approved", "Book borrowing request approved and book issued.")

    def reject_borrow(self):
        self.update_request_status(self.borrow_requests_tree, "borrow_requests", "Rejected")

    def approve_return(self):
        selected = self.return_requests_tree.selection()
        if not selected:
            messagebox.showwarning("Select", "Select a return request.")
            return
        request_id = int(self.return_requests_tree.item(selected[0], "values")[0])
        req = self.db.execute("SELECT * FROM return_requests WHERE id=?",
                              (request_id,)).fetchone()
        if not req or req["status"] != "Pending":
            return
        issue = self.db.execute("SELECT book_id,status FROM issue_records WHERE id=?",
                                (req["issue_id"],)).fetchone()
        if not issue or issue["status"] != "Issued":
            messagebox.showerror("Cannot return", "This issue record is already returned or missing.")
            return
        with self.db:
            self.db.execute("UPDATE issue_records SET status='Returned' WHERE id=?",
                            (req["issue_id"],))
            self.db.execute("""
                INSERT INTO return_records(issue_id,return_date,remarks) VALUES(?,?,?)
            """, (req["issue_id"], date.today().isoformat(), "Returned after user request"))
            self.db.execute("UPDATE books SET available_copies=available_copies+1 WHERE id=?",
                            (issue["book_id"],))
            self.db.execute("UPDATE return_requests SET status='Approved' WHERE id=?",
                            (request_id,))
        self.refresh_all()
        messagebox.showinfo("Approved", "Return request approved.")

    def reject_return(self):
        self.update_request_status(self.return_requests_tree, "return_requests", "Rejected")

    def update_request_status(self, tree, table, status):
        selected = tree.selection()
        if not selected:
            messagebox.showwarning("Select", "Select a request.")
            return
        request_id = int(tree.item(selected[0], "values")[0])
        with self.db:
            self.db.execute(f"UPDATE {table} SET status=? WHERE id=? AND status='Pending'",
                            (status, request_id))
        self.refresh_admin()

    # Refresh screens
    def refresh_admin(self):
        if not self.is_admin or self.admin_tabs is None:
            return
        self.admin_book_tree.delete(*self.admin_book_tree.get_children())
        for r in self.db.execute("SELECT * FROM books ORDER BY title"):
            self.admin_book_tree.insert("", "end", values=(
                r["id"], r["title"], r["author"], r["publisher"], r["category"],
                f'{r["price"]:.2f}', r["total_copies"], r["available_copies"]))
        self.admin_student_tree.delete(*self.admin_student_tree.get_children())
        for r in self.db.execute("SELECT * FROM students ORDER BY name"):
            self.admin_student_tree.insert("", "end", values=(
                r["id"], r["name"], r["roll_number"], r["course"], r["phone"], r["email"]))
        self.borrow_requests_tree.delete(*self.borrow_requests_tree.get_children())
        for r in self.db.execute("""
            SELECT q.id,b.title,q.name,q.roll_number,q.phone,q.request_date,q.status
            FROM borrow_requests q JOIN books b ON b.id=q.book_id ORDER BY q.id DESC
        """):
            self.borrow_requests_tree.insert("", "end", values=tuple(r))
        self.return_requests_tree.delete(*self.return_requests_tree.get_children())
        for r in self.db.execute("""
            SELECT q.id,b.title,q.name,q.roll_number,q.issue_id,q.request_date,q.status
            FROM return_requests q JOIN issue_records i ON i.id=q.issue_id
            JOIN books b ON b.id=i.book_id ORDER BY q.id DESC
        """):
            self.return_requests_tree.insert("", "end", values=tuple(r))
        self.history_tree.delete(*self.history_tree.get_children())
        for r in self.db.execute("""
            SELECT i.id,b.title,s.name,s.roll_number,i.issue_date,i.due_date,
                   COALESCE(r.return_date,''),i.status
            FROM issue_records i JOIN books b ON b.id=i.book_id
            JOIN students s ON s.id=i.student_id
            LEFT JOIN return_records r ON r.issue_id=i.id ORDER BY i.id DESC
        """):
            self.history_tree.insert("", "end", values=tuple(r))

    def refresh_all(self):
        self.refresh_catalog()
        self.refresh_borrow_choices()
        if self.is_admin:
            self.refresh_admin()

    def close(self):
        self.db.close()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = LibraryApp(root)
    root.mainloop()
