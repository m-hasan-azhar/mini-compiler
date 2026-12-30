# Lab Task 06
# Program 1

EPSILON = "ε"
END = "$"

grammar = {
    "E": [["T", "E'"]],
    "E'": [["+", "T", "E'"], [EPSILON]],
    "T": [["F", "T'"]],
    "T'": [["*", "F", "T'"], [EPSILON]],
    "F": [["(", "E", ")"], ["id"]]
}

nonterminals = set(grammar.keys())

def first_of_sequence(sequence, first):
    result = set()
    if not sequence:
        result.add(EPSILON)
        return result
    all_nullable = True
    for symbol in sequence:
        if symbol == EPSILON:
            result.add(EPSILON)
            break
        if symbol not in nonterminals:
            result.add(symbol)
            all_nullable = False
            break
        result |= first[symbol] - {EPSILON}
        if EPSILON not in first[symbol]:
            all_nullable = False
            break
    if all_nullable:
        result.add(EPSILON)
    return result

def compute_first():
    first = {nt: set() for nt in nonterminals}
    changed = True
    while changed:
        changed = False
        for nt, productions in grammar.items():
            for production in productions:
                before = len(first[nt])
                first[nt] |= first_of_sequence(production, first)
                if len(first[nt]) != before:
                    changed = True
    return first

def compute_follow(first):
    follow = {nt: set() for nt in nonterminals}
    follow["E"].add(END)
    changed = True
    while changed:
        changed = False
        for lhs, productions in grammar.items():
            for production in productions:
                for i, symbol in enumerate(production):
                    if symbol not in nonterminals:
                        continue
                    beta = production[i+1:]
                    first_beta = first_of_sequence(beta, first)
                    before = len(follow[symbol])
                    follow[symbol] |= first_beta - {EPSILON}
                    if not beta or EPSILON in first_beta:
                        follow[symbol] |= follow[lhs]
                    if len(follow[symbol]) != before:
                        changed = True
    return follow

first = compute_first()
follow = compute_follow(first)

print("=== PROGRAM 1 ===")
for nt in grammar:
    print(f"FIRST({nt}) = {{ {', '.join(sorted(first[nt]))} }}")
for nt in grammar:
    print(f"FOLLOW({nt}) = {{ {', '.join(sorted(follow[nt]))} }}")


print("\n" + "="*50 + "\n")

# Program 2

grammar = {
    "S": [["A", "B"]],
    "A": [["a", "A"], [EPSILON]],
    "B": [["b", "B"], ["c"]]
}

nonterminals = set(grammar.keys())

first = compute_first()
follow = compute_follow(first)
follow = compute_follow(first)
# reset start symbol
def compute_follow2(first):
    follow = {nt: set() for nt in nonterminals}
    follow["S"].add(END)
    changed = True
    while changed:
        changed = False
        for lhs, productions in grammar.items():
            for production in productions:
                for i, symbol in enumerate(production):
                    if symbol not in nonterminals:
                        continue
                    beta = production[i+1:]
                    first_beta = first_of_sequence(beta, first)
                    before = len(follow[symbol])
                    follow[symbol] |= first_beta - {EPSILON}
                    if not beta or EPSILON in first_beta:
                        follow[symbol] |= follow[lhs]
                    if len(follow[symbol]) != before:
                        changed = True
    return follow

first = compute_first()
follow = compute_follow2(first)

print("=== PROGRAM 2 ===")
for nt in grammar:
    print(f"FIRST({nt}) = {{ {', '.join(sorted(first[nt]))} }}")
for nt in grammar:
    print(f"FOLLOW({nt}) = {{ {', '.join(sorted(follow[nt]))} }}")
