from solution import is_palindrome


def test_simple_palindromes():
    assert is_palindrome("racecar") is True
    assert is_palindrome("abba") is True


def test_not_a_palindrome():
    assert is_palindrome("hello") is False
    assert is_palindrome("ab") is False


def test_ignores_case():
    assert is_palindrome("RaceCar") is True


def test_ignores_spaces_and_punctuation():
    assert is_palindrome("A man, a plan, a canal: Panama") is True
    assert is_palindrome("No 'x' in Nixon") is True


def test_digits_count():
    assert is_palindrome("12321") is True
    assert is_palindrome("0P") is False


def test_empty_and_symbol_only_strings():
    assert is_palindrome("") is True
    assert is_palindrome("?!, ") is True


def test_single_character():
    assert is_palindrome("x") is True
