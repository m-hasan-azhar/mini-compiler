"""Lexical analysis, symbol collection, and recursive-descent parsing.

This module has no Flask or presentation dependencies so each compiler phase
can be read and extended independently.
"""

from dataclasses import dataclass
from typing import Optional


KEYWORDS = {"int", "float", "char", "if", "else", "while", "for", "return"}
TWO_CHARACTER_OPERATORS = {"==", "!=", "<=", ">=", "&&", "||"}
ARITHMETIC_OPERATORS = {"+", "-", "*", "/", "%"}
RELATIONAL_OPERATORS = {"==", "!=", "<", ">", "<=", ">="}


@dataclass(frozen=True)
class Token:
    """A token with a display type, value, and one-based source location."""

    kind: str
    value: str
    line: int
    column: int


@dataclass(frozen=True)
class SyntaxResult:
    """Outcome of parsing the supported Assignment 1 statement grammar."""

    success: bool
    message: str


def tokenize(source: str) -> tuple[list[Token], Optional[str]]:
    """Return tokens and an optional friendly lexical error.

    Errors are values instead of uncaught exceptions so the web route can
    render them and omit all later phases.
    """

    tokens: list[Token] = []
    index = 0
    line = 1
    column = 1
    length = len(source)

    def advance(text: str) -> None:
        nonlocal line, column
        newlines = text.count("\n")
        if newlines:
            line += newlines
            column = len(text.rsplit("\n", 1)[-1]) + 1
        else:
            column += len(text)

    def add(kind: str, value: str, start_line: int, start_column: int) -> None:
        tokens.append(Token(kind, value, start_line, start_column))

    while index < length:
        char = source[index]

        if char.isspace():
            advance(char)
            index += 1
            continue

        if source.startswith("//", index):
            end = source.find("\n", index)
            comment = source[index:] if end == -1 else source[index:end]
            advance(comment)
            index += len(comment)
            continue

        if source.startswith("/*", index):
            end = source.find("*/", index + 2)
            if end == -1:
                return [], f"Unterminated block comment at line {line}, column {column}."
            comment = source[index : end + 2]
            advance(comment)
            index += len(comment)
            continue

        start_line, start_column = line, column

        if char.isalpha() or char == "_":
            end = index + 1
            while end < length and (source[end].isalnum() or source[end] == "_"):
                end += 1
            value = source[index:end]
            add("KEYWORD" if value in KEYWORDS else "IDENTIFIER", value, start_line, start_column)
            advance(value)
            index = end
            continue

        if char.isdigit():
            end = index + 1
            while end < length and source[end].isdigit():
                end += 1
            kind = "INTEGER"
            if end < length and source[end] == "." and end + 1 < length and source[end + 1].isdigit():
                kind = "FLOAT"
                end += 1
                while end < length and source[end].isdigit():
                    end += 1
            value = source[index:end]
            add(kind, value, start_line, start_column)
            advance(value)
            index = end
            continue

        if char in {"'", '"'}:
            quote = char
            end = index + 1
            escaped = False
            while end < length:
                current = source[end]
                if current == quote and not escaped:
                    end += 1
                    break
                if current == "\n" and not escaped:
                    return [], f"Unterminated string at line {start_line}, column {start_column}."
                if current == "\\" and not escaped:
                    escaped = True
                else:
                    escaped = False
                end += 1
            else:
                return [], f"Unterminated string at line {start_line}, column {start_column}."
            value = source[index:end]
            add("STRING", value, start_line, start_column)
            advance(value)
            index = end
            continue

        operator = source[index : index + 2]
        if operator in TWO_CHARACTER_OPERATORS:
            kind = "LOGICAL_OP" if operator in {"&&", "||"} else "REL_OP"
            add(kind, operator, start_line, start_column)
            advance(operator)
            index += 2
            continue

        if char in ARITHMETIC_OPERATORS:
            add("ARITH_OP", char, start_line, start_column)
        elif char in "<>":
            add("REL_OP", char, start_line, start_column)
        elif char == "=":
            add("ASSIGN", char, start_line, start_column)
        elif char in ";,(){}":
            add("SEPARATOR", char, start_line, start_column)
        else:
            return [], f"Illegal character {char!r} at line {line}, column {column}."

        advance(char)
        index += 1

    return tokens, None


def build_symbol_table(tokens: list[Token]) -> list[dict[str, object]]:
    """Collect declared names once, preserving their first declaration order."""

    symbols: list[dict[str, object]] = []
    seen: set[str] = set()
    for index, token in enumerate(tokens[:-1]):
        if token.kind != "KEYWORD" or token.value not in {"int", "float", "char"}:
            continue
        name_token = tokens[index + 1]
        if name_token.kind != "IDENTIFIER" or name_token.value in seen:
            continue
        seen.add(name_token.value)
        symbols.append(
            {"id": len(symbols) + 1, "name": name_token.value, "type": token.value}
        )
    return symbols


def find_duplicate_declarations(tokens: list[Token]) -> list[str]:
    """Return declared names that occur more than once, in first-repeat order."""

    seen: set[str] = set()
    reported: set[str] = set()
    duplicates: list[str] = []
    for index, token in enumerate(tokens[:-1]):
        if token.kind != "KEYWORD" or token.value not in {"int", "float", "char"}:
            continue
        name_token = tokens[index + 1]
        if name_token.kind != "IDENTIFIER":
            continue
        if name_token.value in seen and name_token.value not in reported:
            duplicates.append(name_token.value)
            reported.add(name_token.value)
        seen.add(name_token.value)
    return duplicates


class _Parser:
    """Recursive-descent parser for declarations and assignments."""

    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.position = 0

    def current(self) -> Optional[Token]:
        if self.position < len(self.tokens):
            return self.tokens[self.position]
        return None

    def fail(self, expected: str) -> None:
        token = self.current()
        if token is None:
            position = len(self.tokens) + 1
            found = "end of input"
        else:
            position = self.position + 1
            found = f"{token.value!r} (line {token.line}, column {token.column})"
        raise ValueError(f"Syntax error at token {position}: expected {expected}, found {found}.")

    def match_value(self, value: str) -> bool:
        token = self.current()
        if token is not None and token.value == value:
            self.position += 1
            return True
        return False

    def expect_value(self, value: str, description: Optional[str] = None) -> None:
        if not self.match_value(value):
            self.fail(description or repr(value))

    def parse_program(self) -> None:
        if not self.tokens:
            self.fail("a declaration or assignment")
        while self.current() is not None:
            self.parse_statement()

    def parse_statement(self) -> None:
        token = self.current()
        if token is None:
            self.fail("a declaration or assignment")

        if token.kind == "KEYWORD" and token.value in {"int", "float", "char"}:
            self.position += 1
            self.expect_identifier()
        else:
            self.expect_identifier()

        self.expect_value("=", "'='")
        self.parse_expression()
        self.expect_value(";", "';'")

    def expect_identifier(self) -> None:
        token = self.current()
        if token is None or token.kind != "IDENTIFIER":
            self.fail("an identifier")
        self.position += 1

    def parse_expression(self) -> None:
        self.parse_additive()
        token = self.current()
        if token is not None and token.value in RELATIONAL_OPERATORS:
            self.position += 1
            self.parse_additive()
            next_token = self.current()
            if next_token is not None and next_token.value in RELATIONAL_OPERATORS:
                self.fail("one comparison operator at most")

    def parse_additive(self) -> None:
        self.parse_term()
        while self.current() is not None and self.current().value in {"+", "-"}:
            self.position += 1
            self.parse_term()

    def parse_term(self) -> None:
        self.parse_factor()
        while self.current() is not None and self.current().value in {"*", "/", "%"}:
            self.position += 1
            self.parse_factor()

    def parse_factor(self) -> None:
        token = self.current()
        if token is not None and token.value in {"+", "-"}:
            self.position += 1
            self.parse_factor()
            return
        if token is not None and token.kind in {"IDENTIFIER", "INTEGER", "FLOAT"}:
            self.position += 1
            return
        if self.match_value("("):
            self.parse_expression()
            self.expect_value(")", "')'")
            return
        self.fail("an identifier, number, or '('")


def parse_source(tokens: list[Token]) -> SyntaxResult:
    """Parse the full token stream and return a user-facing verdict."""

    try:
        _Parser(tokens).parse_program()
    except ValueError as error:
        return SyntaxResult(False, str(error))
    except RecursionError:
        return SyntaxResult(False, "Syntax error: expression is nested too deeply.")
    return SyntaxResult(True, "Syntax is valid.")
