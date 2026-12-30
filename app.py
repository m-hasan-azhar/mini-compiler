"""Flask entry point for the Assignment 1 mini compiler."""

from flask import Flask, render_template, request

from compiler_core import (
    build_symbol_table,
    find_duplicate_declarations,
    parse_source,
    tokenize,
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024


@app.route("/", methods=["GET", "POST"])
def index():
    source = ""
    compiled = False
    tokens = []
    symbols = []
    lexical_error = None
    syntax_result = None
    duplicate_names = []

    if request.method == "POST":
        source = request.form.get("source", "")
        compiled = True
        tokens, lexical_error = tokenize(source)

        if lexical_error is None:
            symbols = build_symbol_table(tokens)
            syntax_result = parse_source(tokens)
            if syntax_result.success:
                duplicate_names = find_duplicate_declarations(tokens)

    return render_template(
        "index.html",
        source=source,
        compiled=compiled,
        tokens=tokens,
        symbols=symbols,
        lexical_error=lexical_error,
        syntax_result=syntax_result,
        duplicate_names=duplicate_names,
    )


@app.errorhandler(413)
def request_too_large(_error):
    return render_template(
        "index.html",
        source="",
        compiled=True,
        tokens=[],
        symbols=[],
        lexical_error="Source is too long. Please keep it under 16 KB.",
        syntax_result=None,
        duplicate_names=[],
    ), 413


@app.errorhandler(500)
def compiler_server_error(_error):
    return render_template(
        "index.html",
        source="",
        compiled=True,
        tokens=[],
        symbols=[],
        lexical_error="The compiler could not process this input. Please review the source and try again.",
        syntax_result=None,
        duplicate_names=[],
    ), 500


if __name__ == "__main__":
    app.run(debug=False)
