from contextlib import redirect_stdout
from io import StringIO
import unittest

from src.message import Message


class TestMessages(unittest.TestCase):
  def check_output(self, command, color, label):
    with redirect_stdout(StringIO()) as output:
      command("hello world")
    self.assertEqual(output.getvalue(), f"\x1b[{color}m\n{label}: \x1b[0mhello world\n")

  def test_success_message(self):
    self.check_output(Message.success, 92, "Success")

  def test_warn_message(self):
    self.check_output(Message.warn, 93, "Warning")

  def test_error_message(self):
    self.check_output(Message.error, 91, "Error")
