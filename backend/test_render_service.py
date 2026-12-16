import unittest

from render_service import validate_manim_code


class RenderValidationTests(unittest.TestCase):
    def test_accepts_generated_animation(self):
        source = """
from manim import *

class GeneratedAnimation(Scene):
    def construct(self):
        circle = Circle()
        self.play(Create(circle))
"""
        validate_manim_code(source)

    def test_rejects_missing_scene_class(self):
        source = """
from manim import *

class OtherAnimation(Scene):
    def construct(self):
        pass
"""
        with self.assertRaises(ValueError):
            validate_manim_code(source)

    def test_rejects_dangerous_import(self):
        source = """
import os
from manim import *

class GeneratedAnimation(Scene):
    def construct(self):
        os.system("echo unsafe")
"""
        with self.assertRaises(ValueError):
            validate_manim_code(source)

    def test_rejects_forbidden_call(self):
        source = """
from manim import *

class GeneratedAnimation(Scene):
    def construct(self):
        result = eval("1 + 1")
"""
        with self.assertRaises(ValueError):
            validate_manim_code(source)


if __name__ == "__main__":
    unittest.main()
