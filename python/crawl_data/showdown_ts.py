"""Strict reader of the data tables in Pokémon Showdown's TypeScript files (#147): no Node, nothing is executed.

read_table(text, "Items") returns the literal after `export const Items... =` as Python dicts / lists / strings /
numbers / booleans / None. Any other expression (functions, casts, template strings with code) is skipped by balanced
brackets and returned as OPAQUE. An unbalanced literal, a duplicate key or a missing table raises ShowdownDataError:
a file that changed shape must fail, not lose entries silently.
"""
from __future__ import annotations

import ast
import re

TOKEN = re.compile(r'''\s+|//[^\n]*|/\*.*?\*/
    |(?P<string>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')
    |(?P<template>`(?:[^`\\]|\\.)*`)
    |(?P<number>-?\d+(?:\.\d+)?(?![\w.]))
    |(?P<word>[A-Za-z_$][\w$]*)
    |(?P<punct>.)''', re.S | re.X)
CONSTANTS = {"true": True, "false": False, "null": None}


class ShowdownDataError(ValueError):
    """Showdown's data does not have the shape, rule or name this code knows."""


class _Opaque:
    def __repr__(self) -> str:
        return "OPAQUE"


OPAQUE = _Opaque()   # an expression that is not a plain literal


def _tokens(text: str) -> list[tuple[str, str]]:
    return [(m.lastgroup, m[m.lastgroup]) for m in TOKEN.finditer(text) if m.lastgroup]


class _Reader:
    def __init__(self, tokens: list[tuple[str, str]]):
        self.tokens, self.i = tokens, 0

    def peek(self) -> tuple[str, str]:
        if self.i >= len(self.tokens):
            raise ShowdownDataError("unexpected end of file")
        return self.tokens[self.i]

    def at(self, *chars: str) -> bool:
        kind, text = self.peek()
        return kind == "punct" and text in chars

    def expect(self, char: str) -> None:
        if not self.at(char):
            raise ShowdownDataError(f"expected {char!r}, got {self.peek()[1]!r} (token {self.i})")
        self.i += 1

    def skip(self) -> None:
        """Skip an expression or method body up to the , or closing bracket that ends it."""
        depth = 0
        while depth or not self.at(",", ")", "]", "}", ";"):
            if self.at("(", "[", "{"):
                depth += 1
            elif self.at(")", "]", "}"):
                depth -= 1
            self.i += 1

    def value(self):
        start, (kind, text) = self.i, self.peek()
        if kind == "string":
            self.i += 1
            out = ast.literal_eval(text)
        elif kind == "number":
            self.i += 1
            out = float(text) if "." in text else int(text)
        elif kind == "word" and text in CONSTANTS:
            self.i += 1
            out = CONSTANTS[text]
        elif self.at("{"):
            out = self.object()
        elif self.at("["):
            out = self.array()
        else:
            out = OPAQUE
        if out is OPAQUE or not self.at(",", "]", "}", ";"):   # more follows ("x" + y, a cast...): not a literal
            self.i = start
            self.skip()
            return OPAQUE
        return out

    def array(self) -> list:
        self.expect("[")
        out = []
        while not self.at("]"):
            out.append(self.value())
            if not self.at("]"):
                self.expect(",")
        self.expect("]")
        return out

    def object(self) -> dict:
        self.expect("{")
        out: dict = {}
        while not self.at("}"):
            kind, text = self.peek()
            if kind not in ("string", "number", "word"):
                raise ShowdownDataError(f"unsupported key {text!r} (token {self.i})")
            key = ast.literal_eval(text) if kind == "string" else text
            if key in out:
                raise ShowdownDataError(f"duplicate key {key!r}")
            self.i += 1
            if self.at(":"):
                self.i += 1
                out[key] = self.value()
            else:                                  # method shorthand: onStart(pokemon) {...}
                self.skip()
                out[key] = OPAQUE
            if not self.at("}"):
                self.expect(",")
        self.expect("}")
        return out


def read_table(text: str, name: str):
    """The literal exported as `name`; exactly one such line must be outside comments."""
    comments = [m.span() for m in TOKEN.finditer(text) if m[0].startswith("/*")]
    starts = [m.end() for m in re.finditer(rf"^export const {re.escape(name)}\b[^\n]*? = (?=[\[{{])", text, re.M)
              if not any(a <= m.start() < b for a, b in comments)]
    if len(starts) != 1:
        raise ShowdownDataError(f"{len(starts)} `export const {name}` in the file, expected 1")
    reader = _Reader(_tokens(text[starts[0]:]))
    out = reader.value()
    reader.expect(";")
    if out is OPAQUE:
        raise ShowdownDataError(f"{name} is not a literal")
    return out
