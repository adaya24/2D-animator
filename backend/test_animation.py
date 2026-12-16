from manim import *

class FirstAnimation(Scene):
    def construct(self):
        circle = Circle(color=BLUE)
        self.play(Create(circle))

        square = Square(color=RED)
        self.play(Transform(circle, square))

        self.play(Rotate(square, angle=PI))
        self.wait(2)