"""Safe arithmetic / expression calculator for LifePilot.

Parses a restricted mathematical expression with the ``ast`` module instead of
using eval(), so only numbers and a whitelist of math operations are allowed.
"""

from __future__ import annotations

import ast
import math

TOOL_NAME = "calculator"
TOOL_DESCRIPTION = (
    "Evaluate a mathematical expression and return the numeric result. "
    "Use this for budgets, percentages, unit conversions, tip/tax math, "
    "compound interest, or any arithmetic you do not want to do by hand. "
    "Supports + - * / ** % // and functions like sqrt, round, abs, min, max, "
    "and constants pi/e. Example: '1200 * 1.08 / 12'."
)

_ALLOWED_FUNCS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "pow": pow,
    "floor": math.floor,
    "ceil": math.ceil,
    "log": math.log,
    "log10": math.log10,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
}
_ALLOWED_CONSTS = {"pi": math.pi, "e": math.e}


class _Evaluator(ast.NodeVisitor):
    def visit_Expression(self, node):
        return self.visit(node.body)

    def visit_Constant(self, node):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError("Only numeric constants are allowed.")

    def visit_Name(self, node):
        if node.id in _ALLOWED_CONSTS:
            return _ALLOWED_CONSTS[node.id]
        raise ValueError(f"Unknown name: {node.id}")

    def visit_BinOp(self, node):
        left, right = self.visit(node.left), self.visit(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.FloorDiv):
            return left // right
        if isinstance(node.op, ast.Mod):
            return left % right
        if isinstance(node.op, ast.Pow):
            return left**right
        raise ValueError("Unsupported operator.")

    def visit_UnaryOp(self, node):
        value = self.visit(node.operand)
        if isinstance(node.op, ast.UAdd):
            return +value
        if isinstance(node.op, ast.USub):
            return -value
        raise ValueError("Unsupported unary operator.")

    def visit_Call(self, node):
        if not isinstance(node.func, ast.Name) or node.func.id not in _ALLOWED_FUNCS:
            raise ValueError("Unsupported function call.")
        args = [self.visit(arg) for arg in node.args]
        return _ALLOWED_FUNCS[node.func.id](*args)

    def generic_visit(self, node):
        raise ValueError(f"Unsupported expression element: {type(node).__name__}")


def run(expression: str) -> str:
    """Safely evaluate *expression* and return a formatted result string."""
    expression = (expression or "").strip()
    if not expression:
        return "Error: empty expression."
    try:
        tree = ast.parse(expression, mode="eval")
        value = _Evaluator().visit(tree)
        if isinstance(value, float) and not math.isfinite(value):
            return "Error: result is not a finite number."
        if isinstance(value, float):
            value = round(value, 10)
        return f"{expression} = {value}"
    except ZeroDivisionError:
        return "Error: division by zero."
    except Exception as exc:
        return f"Error evaluating expression: {exc}"
