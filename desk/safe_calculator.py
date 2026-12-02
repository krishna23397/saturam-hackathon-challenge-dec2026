"""Restricted deterministic business arithmetic."""

import ast
import operator
from decimal import Decimal, localcontext, DecimalException

MAX_LENGTH = 200
MAX_NODES = 64
MAX_ABS_VALUE = Decimal("1e18")

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}

UNARY_OPERATORS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


class CalculationError(ValueError):
    """Invalid or unsafe arithmetic expression."""


def bounded(value):
    if not value.is_finite():
        raise CalculationError("Non-finite value")

    if value != 0 and value.adjusted() < -100:
        raise CalculationError("Numeric scale exceeds limit")

    if abs(value) > MAX_ABS_VALUE:
        raise CalculationError("Value exceeds allowed limit")

    return value


def evaluate_expression(expression):
    """Evaluate arithmetic without eval or exec."""

    if not isinstance(expression, str):
        raise CalculationError("Expression must be text")

    expression = expression.strip()

    if not expression or len(expression) > MAX_LENGTH:
        raise CalculationError("Invalid expression length")

    try:
        tree = ast.parse(expression, mode="eval")
    except (SyntaxError, RecursionError):
        raise CalculationError("Invalid arithmetic syntax") from None

    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise CalculationError("Expression too complex")

    def visit(node):
        if isinstance(node, ast.Constant):
            if type(node.value) not in (int, float):
                raise CalculationError("Only numbers allowed")

            literal = ast.get_source_segment(
                expression, node
            )

            return bounded(Decimal(literal))

        if isinstance(node, ast.BinOp):
            operation = OPERATORS.get(type(node.op))

            if operation is None:
                raise CalculationError("Operator not allowed")

            return bounded(
                operation(visit(node.left), visit(node.right))
            )

        if isinstance(node, ast.UnaryOp):
            operation = UNARY_OPERATORS.get(type(node.op))

            if operation is None:
                raise CalculationError("Operator not allowed")

            return bounded(operation(visit(node.operand)))

        raise CalculationError("Unsupported expression")

    try:
        with localcontext() as context:
            context.prec = 34
            result = visit(tree.body)

            if result == 0:
                return "0"

            return format(result.normalize(), "f")

    except (DecimalException, ArithmeticError, RecursionError):
        raise CalculationError("Arithmetic failed") from None
