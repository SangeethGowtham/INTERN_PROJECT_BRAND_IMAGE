import py_compile
try:
    py_compile.compile("app.py", doraise=True)
    print("app.py is syntactically valid.")
except py_compile.PyCompileError as e:
    print(f"Syntax error in app.py:\n{e}")
