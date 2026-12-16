import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from llm_service import generate_manim_code
from render_service import validate_manim_code


class AlgorithmAnimationGenerationTests(unittest.TestCase):
    def test_insertion_sort_uses_correct_shift_and_insert_steps(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            source = generate_manim_code("Show how insertion sort works.")

        validate_manim_code(source)
        self.assertIn("while j >= 0 and values[j] > key:", source)
        self.assertIn("values[j + 1] = values[j]", source)
        self.assertIn("values[insert_at] = key", source)

    def test_merge_sort_shows_real_merge_passes_and_checks_final_order(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            source = generate_manim_code("Show merge sort.")

        validate_manim_code(source)
        self.assertIn("for pass_number, run_width in enumerate((1, 2, 4), start=1):", source)
        self.assertIn("if left_value <= right_value:", source)
        self.assertIn("output_values[destination] = source_values[selected]", source)
        self.assertIn("assert source_values == sorted(values)", source)
        self.assertIn("38, 27, 43, 3, 9, 82, 10, 5", source)

    def test_insertion_sort_hyphenated_prompt_is_recognized(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            source = generate_manim_code("Animate insertion-sort.")

        self.assertIn("Insertion Sort", source)

    @patch("llm_service.Groq")
    def test_general_requests_use_a_stepwise_teaching_prompt(self, groq_constructor):
        source = """from manim import *

class GeneratedAnimation(Scene):
    def construct(self):
        self.add(Text("Worked example"))
"""
        groq_constructor.return_value.chat.completions.create.return_value = (
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=source))]
            )
        )
        request = "Explain 3/4 + 1/2, trace a Python loop, or show quicksort."

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}):
            generated = generate_manim_code(request)

        messages = groq_constructor.return_value.chat.completions.create.call_args.kwargs[
            "messages"
        ]
        system_prompt = messages[0]["content"]
        self.assertIn("For mathematics", system_prompt)
        self.assertIn("For programming", system_prompt)
        self.assertIn("For sorting or other algorithms", system_prompt)
        self.assertIn(request, messages[1]["content"])
        validate_manim_code(generated)


if __name__ == "__main__":
    unittest.main()
