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


# Assignment 2 grammar (ε means the empty production):
#   decl -> type id = expr ; decl | id = expr ; decl | ε
#   expr -> term rest
#   rest -> op expr | ε
#   term -> id | number | ( expr ) | + term | - term
# Here op is one arithmetic or relational operator. This grammar gives the
# requested four hand-computed non-terminals and an LL(1) table. TAC applies
# conventional arithmetic precedence when translating an accepted expression.
_END = "$"
_EPSILON = "ε"
_OPERATORS = {"+", "-", "*", "/", "%", "==", "!=", "<", ">", "<=", ">="}


def first_follow() -> list[dict[str, object]]:
    """Return the hand-computed FIRST and FOLLOW sets for the A2 grammar."""

    return [
        {"symbol": "decl", "first": ["type", "id", _EPSILON], "follow": [_END]},
        {"symbol": "expr", "first": ["id", "number", "(", "+", "-"], "follow": [";", ")"]},
        {"symbol": "rest", "first": ["+", "-", "*", "/", "%", "==", "!=", "<", ">", "<=", ">=", _EPSILON], "follow": [";", ")"]},
        {"symbol": "term", "first": ["id", "number", "(", "+", "-"], "follow": ["+", "-", "*", "/", "%", "==", "!=", "<", ">", "<=", ">=", ";", ")"]},
    ]


def _ll1_productions() -> dict[tuple[str, str], list[str]]:
    """Hand-built predictive parsing table, keyed by nonterminal/lookahead."""

    table: dict[tuple[str, str], list[str]] = {
        ("decl", "type"): ["type", "id", "=", "expr", ";", "decl"],
        ("decl", "id"): ["id", "=", "expr", ";", "decl"],
        ("decl", _END): [],
        ("expr", "id"): ["term", "rest"],
        ("expr", "number"): ["term", "rest"],
        ("expr", "("): ["term", "rest"],
        ("expr", "+"): ["term", "rest"],
        ("expr", "-"): ["term", "rest"],
        ("term", "id"): ["id"],
        ("term", "number"): ["number"],
        ("term", "("): ["(", "expr", ")"],
        ("term", "+"): ["+", "term"],
        ("term", "-"): ["-", "term"],
        ("rest", ";"): [],
        ("rest", ")"): [],
    }
    for operator in sorted(_OPERATORS):
        table[("rest", operator)] = [operator, "expr"]
    return table


def ll1_table() -> dict[str, object]:
    """Return a display-ready hand-built LL(1) parsing table."""

    columns = ["type", "id", "number", "+", "-", "*", "/", "%", "==", "!=", "<", ">", "<=", ">=", "(", ")", "=", ";", _END]
    productions = _ll1_productions()
    rows: list[dict[str, object]] = []
    for nonterminal in ("decl", "expr", "rest", "term"):
        cells: dict[str, str] = {}
        for column in columns:
            production = productions.get((nonterminal, column))
            if production is not None:
                cells[column] = " ".join(production) if production else _EPSILON
        rows.append({"symbol": nonterminal, "cells": cells})
    return {"columns": columns, "rows": rows}


def _lookahead(token: Optional[Token]) -> str:
    if token is None:
        return _END
    if token.kind == "KEYWORD" and token.value in {"int", "float", "char"}:
        return "type"
    if token.kind == "IDENTIFIER":
        return "id"
    if token.kind in {"INTEGER", "FLOAT"}:
        return "number"
    return token.value


def _matches_terminal(symbol: str, token: Optional[Token]) -> bool:
    if symbol == _END:
        return token is None
    if token is None:
        return False
    if symbol == "type":
        return token.kind == "KEYWORD" and token.value in {"int", "float", "char"}
    if symbol == "id":
        return token.kind == "IDENTIFIER"
    if symbol == "number":
        return token.kind in {"INTEGER", "FLOAT"}
    return token.value == symbol


def ll1_trace(tokens: list[Token]) -> list[dict[str, object]]:
    """Trace the hand-built LL(1) table over the complete source program."""

    table = _ll1_productions()
    stack = [_END, "decl"]
    cursor = 0
    trace: list[dict[str, object]] = []
    limit = max(40, len(tokens) * 8 + 20)

    def record(action: str) -> None:
        current = tokens[cursor:]
        remaining = " ".join(token.value for token in current)
        if remaining:
            remaining += " "
        remaining += _END
        trace.append({
            "step": len(trace) + 1,
            "stack": " ".join(reversed(stack)),
            "remaining": remaining,
            "action": action,
        })

    while stack and len(trace) < limit:
        top = stack[-1]
        token = tokens[cursor] if cursor < len(tokens) else None
        current = _lookahead(token)

        if top == _END and token is None:
            record("ACCEPT")
            return trace

        if top not in {"decl", "expr", "rest", "term"}:
            if _matches_terminal(top, token):
                stack.pop()
                if token is not None:
                    cursor += 1
                    record(f"MATCH {token.value}")
                else:
                    record("MATCH $")
                continue
            record(f"ERROR: expected {top}")
            return trace

        production = table.get((top, current))
        if production is None:
            record(f"ERROR: no rule for {top} with {current}")
            return trace

        stack.pop()
        for symbol in reversed(production):
            stack.append(symbol)
        record(f"{top} → {' '.join(production) if production else _EPSILON}")

    if not trace or trace[-1]["action"] != "ACCEPT":
        record("ERROR: parse step limit reached")
    return trace


def _statements(tokens: list[Token]) -> list[tuple[str, list[Token]]]:
    """Extract each assignment target and its right-hand expression."""

    statements: list[tuple[str, list[Token]]] = []
    index = 0
    while index < len(tokens):
        if tokens[index].value in {"int", "float", "char"}:
            index += 1
        target = tokens[index].value
        index += 1  # target
        index += 1  # '='
        expression: list[Token] = []
        depth = 0
        while index < len(tokens):
            token = tokens[index]
            if token.value == "(" :
                depth += 1
            elif token.value == ")":
                depth -= 1
            elif token.value == ";" and depth == 0:
                break
            expression.append(token)
            index += 1
        statements.append((target, expression))
        index += 1  # semicolon
    return statements


def shift_reduce_trace(tokens: list[Token]) -> list[dict[str, object]]:
    """Return one bottom-up shift/reduce trace for each assignment expression."""

    traces: list[dict[str, object]] = []
    precedence = {"==": 0, "!=": 0, "<": 0, ">": 0, "<=": 0, ">=": 0,
                  "+": 1, "-": 1, "*": 2, "/": 2, "%": 2, "u+": 3, "u-": 3}

    for statement_number, (_target, expression) in enumerate(_statements(tokens), start=1):
        stack: list[str] = []
        trace: list[dict[str, object]] = []
        cursor = 0

        def record(action: str) -> None:
            remaining = " ".join(token.value for token in expression[cursor:])
            if remaining:
                remaining += " "
            remaining += _END
            trace.append({"step": len(trace) + 1, "stack": " ".join(stack) or "∅",
                          "remaining": remaining, "action": action})

        def reduce_top() -> bool:
            if not stack or stack[-1] == "(":
                return False
            if stack[-1] in {"id", "number"}:
                atom = stack.pop()
                stack.append("E")
                record(f"REDUCE {atom} → E")
                return True
            if stack[-1] != "E" or len(stack) < 2:
                return False
            operator = stack[-2]
            if operator in {"u+", "u-"}:
                stack.pop()
                stack.pop()
                stack.append("E")
                record(f"REDUCE {operator[1]} E → E")
                return True
            if operator in precedence and len(stack) >= 3:
                right = stack.pop()
                stack.pop()  # binary operator
                left = stack.pop()
                stack.append("E")
                record(f"REDUCE {left} {operator} {right} → E")
                return True
            return False

        def pending_operator() -> Optional[str]:
            if stack and stack[-1] in precedence:
                return stack[-1]
            if len(stack) >= 2 and stack[-1] == "E" and stack[-2] in precedence:
                return stack[-2]
            return None

        expecting_operand = True
        while cursor < len(expression):
            token = expression[cursor]
            if token.kind in {"IDENTIFIER", "INTEGER", "FLOAT"}:
                stack.append("id" if token.kind == "IDENTIFIER" else "number")
                cursor += 1
                expecting_operand = False
                record(f"SHIFT {token.value}")
                reduce_top()
                continue

            value = token.value
            if value == "(" :
                stack.append(value)
                cursor += 1
                expecting_operand = True
                record("SHIFT (")
                continue

            if value == ")":
                while (stack and stack[-1] != "("
                       and not (stack[-1] == "E" and len(stack) >= 2 and stack[-2] == "(")):
                    if pending_operator() is None:
                        break
                    if not reduce_top():
                        break
                if stack and stack[-1] == "E" and len(stack) >= 2 and stack[-2] == "(":
                    stack.pop()  # inner expression
                    stack.pop()  # opening parenthesis
                    stack.append("E")
                    cursor += 1
                    expecting_operand = False
                    record("REDUCE ( E ) → E")
                    continue
                if stack and stack[-1] == "(":
                    stack.pop()
                    stack.append("E")
                    cursor += 1
                    expecting_operand = False
                    record("REDUCE ( E ) → E")
                    continue
                cursor += 1
                record("ERROR: unmatched )")
                break

            operator = value
            if operator in {"+", "-"} and expecting_operand:
                operator = "u" + operator
            while (pending_operator() is not None
                   and (precedence[pending_operator()] > precedence[operator]
                        or (precedence[pending_operator()] == precedence[operator]
                            and not operator.startswith("u")))):
                if not reduce_top():
                    break
            stack.append(operator)
            cursor += 1
            expecting_operand = True
            record(f"SHIFT {value}")

        while stack and "(" not in stack and pending_operator() is not None:
            if not reduce_top():
                break
        if stack == ["E"]:
            record("ACCEPT")
        else:
            record("ERROR: expression could not be reduced")
        traces.append({"title": f"Expression {statement_number} · {_target}", "rows": trace})
    return traces


def _expression_postfix(expression: list[Token]) -> list[tuple[str, str]]:
    output: list[tuple[str, str]] = []
    operators: list[str] = []
    precedence = {"==": 0, "!=": 0, "<": 0, ">": 0, "<=": 0, ">=": 0,
                  "+": 1, "-": 1, "*": 2, "/": 2, "%": 2, "u+": 3, "u-": 3}
    expecting_operand = True

    for token in expression:
        if token.kind in {"IDENTIFIER", "INTEGER", "FLOAT"}:
            output.append(("value", token.value))
            expecting_operand = False
        elif token.value == "(":
            operators.append("(")
            expecting_operand = True
        elif token.value == ")":
            while operators and operators[-1] != "(":
                output.append(("operator", operators.pop()))
            if not operators:
                raise ValueError("Mismatched parentheses in expression.")
            operators.pop()
            expecting_operand = False
        else:
            operator = "u" + token.value if token.value in {"+", "-"} and expecting_operand else token.value
            while (operators and operators[-1] != "("
                   and (precedence[operators[-1]] > precedence[operator]
                        or (precedence[operators[-1]] == precedence[operator]
                            and not operator.startswith("u")))):
                output.append(("operator", operators.pop()))
            operators.append(operator)
            expecting_operand = True

    while operators:
        operator = operators.pop()
        if operator == "(":
            raise ValueError("Mismatched parentheses in expression.")
        output.append(("operator", operator))
    return output


def generate_tac(expression: list[Token] | str, result_name: Optional[str] = None) -> list[str]:
    """Generate three-address code for source tokens or one expression string."""

    if isinstance(expression, str):
        parsed_tokens, error = tokenize(expression)
        if error:
            raise ValueError(error)
        statements = [(result_name or "result", parsed_tokens)]
    else:
        statements = _statements(expression)

    code: list[str] = []
    temporary = 1
    for target, rhs in statements:
        postfix = _expression_postfix(rhs)
        values: list[str] = []
        for kind, value in postfix:
            if kind == "value":
                values.append(value)
            elif value in {"u+", "u-"}:
                if not values:
                    raise ValueError("Invalid unary expression.")
                operand = values.pop()
                if value == "u+":
                    values.append(operand)
                else:
                    name = f"t{temporary}"
                    temporary += 1
                    code.append(f"{name} = - {operand}")
                    values.append(name)
            else:
                if len(values) < 2:
                    raise ValueError("Invalid expression for three-address code.")
                right, left = values.pop(), values.pop()
                name = f"t{temporary}"
                temporary += 1
                code.append(f"{name} = {left} {value} {right}")
                values.append(name)
        if len(values) != 1:
            raise ValueError("Invalid expression for three-address code.")
        code.append(f"{target} = {values[0]}")
    return code


def generate_target(tac: list[str]) -> list[str]:
    """Translate TAC into simple two-register pseudo assembly."""

    instructions: list[str] = []
    operation_names = {"+": "ADD", "-": "SUB", "*": "MUL", "/": "DIV", "%": "MOD",
                       "==": "CMPEQ", "!=": "CMPNE", "<": "CMPLT", ">": "CMPGT",
                       "<=": "CMPLE", ">=": "CMPGE"}
    for line in tac:
        if "=" not in line:
            raise ValueError(f"Invalid TAC: {line}")
        target, rhs = (part.strip() for part in line.split("=", 1))
        parts = rhs.split()
        if len(parts) == 1:
            instructions.extend((f"LOAD R1, {parts[0]}", f"STORE {target}, R1"))
        elif len(parts) == 2 and parts[0] == "-":
            instructions.extend((f"LOAD R1, {parts[1]}", "NEG R1", f"STORE {target}, R1"))
        elif len(parts) == 3:
            left, operator, right = parts
            operation = operation_names.get(operator)
            if operation is None:
                raise ValueError(f"Unsupported operator: {operator}")
            instructions.extend((f"LOAD R1, {left}", f"LOAD R2, {right}",
                                 f"{operation} R1, R2", f"STORE {target}, R1"))
        else:
            raise ValueError(f"Invalid TAC: {line}")
    return instructions
