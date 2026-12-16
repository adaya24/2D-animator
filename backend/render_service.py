import ast

FORBIDDEN_CALL_NAMES = {
    "__import__",
    "compile",
    "eval",
    "exec",
    "getattr",
    "globals",
    "locals",
    "open",
    "setattr",
}


def validate_manim_code(source: str) -> None:
    if len(source) > 100_000:
        raise ValueError("Generated code is too large.")

    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        raise ValueError(f"Generated code has invalid Python syntax: {error}") from error

    animation_classes = [
        node for node in tree.body if isinstance(node, ast.ClassDef)
    ]
    matching_classes = [
        node
        for node in animation_classes
        if node.name == "GeneratedAnimation"
        and any(
            isinstance(base, ast.Name) and base.id == "Scene"
            for base in node.bases
        )
    ]
    if len(animation_classes) != 1 or len(matching_classes) != 1:
        raise ValueError(
            "Generated code must define exactly one GeneratedAnimation(Scene) class."
        )

    if not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "construct"
        for node in matching_classes[0].body
    ):
        raise ValueError("GeneratedAnimation must define construct(self).")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] != "manim" for alias in node.names):
                raise ValueError("Generated code may import only the manim module.")
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.module.split(".")[0] != "manim":
                raise ValueError("Generated code may import only from the manim module.")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALL_NAMES:
                raise ValueError(f"Generated code contains forbidden call: {node.func.id}")

