import html
import json
import unittest

from helpers import Drawing, rect
from typlore.layout import OVERLAP, Box, Collision, page_collisions


class Shapes(unittest.TestCase):
    def test_a_wide_flat_shape_in_an_elements_fill_is_not_its_box(self):
        drawing = Drawing().node(10, 10)
        drawing.add(rect(100, 50, 60, 5, fill=drawing.paint(0, "fill")))
        self.assertEqual(drawing.measured().elements[0].box, Box(10, 10, 47, 31))

    def test_an_open_path_in_an_elements_fill_is_not_a_shape(self):
        drawing = Drawing().node(10, 10)
        drawing.add(f'<path fill="{drawing.paint(0, "fill")}" d="M 100 50 h 60 v 40"/>')
        self.assertEqual(drawing.measured().elements[0].box, Box(10, 10, 47, 31))


class Captions(unittest.TestCase):
    def test_a_caption_of_49_characters_is_quoted_as_its_first_47_and_an_ellipsis(self):
        drawing = Drawing().node(10, 10).node(12, 12, name="b")
        key_map = html.escape(json.dumps(drawing.key_map()))
        page = (f'<figure><div class="tl-drawing" data-tl-key-map="{key_map}">{drawing.svg()}</div>'
                f'<figcaption>{"c" * 47}de</figcaption></figure>')
        self.assertEqual(page_collisions(page), [Collision(
            f'diagram "{"c" * 47}…"', OVERLAP, "two boxes overlap", "14% across, 20% down", ("node a", "node b"))])


if __name__ == "__main__":
    unittest.main()
