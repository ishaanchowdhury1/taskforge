import pytest

from solution import parse_csv


def test_empty_input():
    assert parse_csv("") == []


def test_basic_rows_and_trailing_newline():
    assert parse_csv("a,b,c") == [["a", "b", "c"]]
    assert parse_csv("a,b,c\n1,2,3\n") == [["a", "b", "c"], ["1", "2", "3"]]
    assert parse_csv("a,b\r\n1,2\r\n") == [["a", "b"], ["1", "2"]]
    assert parse_csv("a,b\r1,2\r") == [["a", "b"], ["1", "2"]]


def test_blank_lines_and_trailing_delimiters():
    assert parse_csv("\n") == [[""]]
    assert parse_csv("a\n\nb\n") == [["a"], [""], ["b"]]
    assert parse_csv("a,b,") == [["a", "b", ""]]
    assert parse_csv(",") == [["", ""]]
    assert parse_csv(",,\n1") == [["", "", ""], ["1"]]


def test_whitespace_preserved_literally():
    assert parse_csv(" a , b \n  ,x") == [[" a ", " b "], ["  ", "x"]]


def test_quoted_fields_and_escaped_quotes():
    assert parse_csv('"hello, world","say ""hi"""') == [["hello, world", 'say "hi"']]
    assert parse_csv('"""only""",a') == [['"only"', "a"]]
    assert parse_csv('""') == [[""]]


def test_newlines_and_cr_inside_quoted_fields():
    text = '"line1\nline2","cr\rhere","crlf\r\nhere"\nnext,row'
    assert parse_csv(text) == [
        ["line1\nline2", "cr\rhere", "crlf\r\nhere"],
        ["next", "row"],
    ]


def test_quoted_field_at_end_of_row_with_line_endings():
    assert parse_csv('"a"\r\n"b"') == [["a"], ["b"]]
    assert parse_csv('"a"\r"b"') == [["a"], ["b"]]
    assert parse_csv('"a"\n"b"\n') == [["a"], ["b"]]


def test_ragged_rows_and_empty_quoted_delimiter_field():
    assert parse_csv('a,b\n1\n"",""') == [["a", "b"], ["1"], ["", ""]]


def test_custom_delimiters():
    assert parse_csv("a;b;\"c;d\"\n1;2;3", delimiter=";") == [["a", "b", "c;d"], ["1", "2", "3"]]
    assert parse_csv("a\tb\t\"c\td\"", delimiter="\t") == [["a", "b", "c\td"]]


def test_quote_in_unquoted_field_raises():
    with pytest.raises(ValueError):
        parse_csv('ab"cd,e')
    with pytest.raises(ValueError):
        parse_csv(' "quoted"')


def test_text_after_closing_quote_raises():
    with pytest.raises(ValueError):
        parse_csv('"abc"x,y')
    with pytest.raises(ValueError):
        parse_csv('"abc" ,y')


def test_unterminated_quote_raises():
    with pytest.raises(ValueError):
        parse_csv('"unterminated')
    with pytest.raises(ValueError):
        parse_csv('a,"b""')
    with pytest.raises(ValueError):
        parse_csv('"')


@pytest.mark.parametrize("bad_delimiter", ["", ",,", '"', "\n", "\r", 1, None])
def test_invalid_delimiter_raises(bad_delimiter):
    with pytest.raises(ValueError):
        parse_csv("a,b", delimiter=bad_delimiter)


@pytest.mark.parametrize("bad_text", [None, 123, b"a,b"])
def test_invalid_text_type_raises(bad_text):
    with pytest.raises(ValueError):
        parse_csv(bad_text)
