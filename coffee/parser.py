"""Recursive-descent parser for COFFEE v0.1.

Grammar (v0.1):

    file       := statement* EOF
    statement  := material | stack | band | target | program
    material   := 'material' NAME '{' props '}'
    stack      := 'stack' NAME '{' (layer | backing)* '}'
    band       := 'band' NAME '{' props '}'
    target     := 'target' NAME '{' props '}'
    program    := 'program' NAME '{' props '}'
    layer      := 'layer' ':' NAME NUMBER [unit]
    backing    := 'backing' ':' NAME
    prop       := NAME ':' value [',']
    value      := NUMBER [unit] | NAME [NUMBER [unit]]

Properties are comma-optional (a following NAME ':' starts a new property).
Statements may appear in any order; references resolve after parsing.
"""

from .ast_nodes import Band, Layer, Material, ProgramFile, ProgramSpec, Stack, Target
from .lexer import CoffeeSyntaxError, tokenize

STATEMENT_KEYWORDS = ("material", "stack", "band", "target", "program")


class _Parser:
    def __init__(self, tokens):
        self.toks = tokens
        self.i = 0

    # -- token helpers ---------------------------------------------------
    def peek(self, offset=0):
        j = min(self.i + offset, len(self.toks) - 1)
        return self.toks[j]

    def next(self):
        tok = self.toks[self.i]
        if tok.kind != "eof":
            self.i += 1
        return tok

    def expect(self, kind):
        tok = self.next()
        if tok.kind != kind:
            raise CoffeeSyntaxError(
                "expected %s, got %r (%s) at line %d" % (kind, tok.value, tok.kind, tok.line)
            )
        return tok

    def expect_name(self):
        return self.expect("name").value

    def skip_commas(self):
        while self.peek().kind == "comma":
            self.next()

    # -- statements ------------------------------------------------------
    def parse_file(self):
        tree = ProgramFile()
        while True:
            tok = self.peek()
            if tok.kind == "eof":
                return tree
            if tok.kind != "name" or tok.value not in STATEMENT_KEYWORDS:
                raise CoffeeSyntaxError(
                    "expected a statement keyword (material/stack/band/target/program), "
                    "got %r at line %d" % (tok.value or tok.kind, tok.line)
                )
            keyword = self.next().value
            if keyword == "material":
                self._parse_material(tree)
            elif keyword == "stack":
                self._parse_stack(tree)
            elif keyword == "band":
                self._parse_band(tree)
            elif keyword == "target":
                self._parse_target(tree)
            else:
                self._parse_program(tree)

    def _decl_header(self, kind):
        name = self.expect_name()
        if name in STATEMENT_KEYWORDS:
            raise CoffeeSyntaxError("%s name cannot be a keyword: %r" % (kind, name))
        self.expect("lbrace")
        return name

    def _parse_material(self, tree):
        name = self._decl_header("material")
        mat = Material(name)
        while self.peek().kind != "rbrace":
            key, value = self._parse_prop()
            if key == "density":
                mat.density = self._numeric(key, value)
            elif key == "sound_speed":
                mat.sound_speed = self._numeric(key, value)
            elif key == "loss_factor":
                mat.loss_factor = self._numeric(key, value)
            else:
                raise CoffeeSyntaxError("unknown material property %r at line %d" % (key, self.peek().line))
        self.expect("rbrace")
        tree.materials[name] = mat

    def _parse_stack(self, tree):
        name = self._decl_header("stack")
        stack = Stack(name)
        while self.peek().kind != "rbrace":
            tok = self.peek()
            if tok.kind != "name" or tok.value not in ("layer", "backing"):
                raise CoffeeSyntaxError(
                    "expected layer or backing in stack, got %r at line %d" % (tok.value, tok.line)
                )
            self.next()
            if tok.value == "backing":
                b = self.expect_name()
                stack.backing = b
            else:
                mat = self.expect_name()
                num = self.expect("number")
                unit = None
                if self.peek().kind == "unit":
                    unit = self.next().value
                stack.layers.append(Layer(mat, (float(num.value), unit)))
            self.skip_commas()
        self.expect("rbrace")
        tree.stacks[name] = stack

    def _parse_band(self, tree):
        name = self._decl_header("band")
        band = Band(name)
        while self.peek().kind != "rbrace":
            key, value = self._parse_prop()
            if key == "from":
                band.f_min = self._numeric(key, value)
            elif key == "to":
                band.f_max = self._numeric(key, value)
            elif key == "points":
                band.points = self._numeric(key, value)
            else:
                raise CoffeeSyntaxError("unknown band property %r" % key)
        self.expect("rbrace")
        tree.bands[name] = band

    def _parse_target(self, tree):
        name = self._decl_header("target")
        target = Target(name)
        while self.peek().kind != "rbrace":
            key, value = self._parse_prop()
            if key == "absorption_min":
                target.absorption_min = self._numeric(key, value)
            else:
                raise CoffeeSyntaxError("unknown target property %r" % key)
        self.expect("rbrace")
        tree.targets[name] = target

    def _parse_program(self, tree):
        name = self._decl_header("program")
        spec = ProgramSpec(name)
        while self.peek().kind != "rbrace":
            key, value = self._parse_prop()
            if key == "medium":
                spec.medium_name = value[1]
            elif key == "stack":
                spec.stack_name = value[1]
            elif key == "band":
                spec.band_name = value[1]
            elif key == "target":
                spec.target_name = value[1]
            else:
                raise CoffeeSyntaxError("unknown program property %r" % key)
        self.expect("rbrace")
        tree.programs[name] = spec

    # -- properties -------------------------------------------------------
    def _parse_prop(self):
        """Return (key, value). value is ('number', float, unit) or ('name', str)."""
        key = self.expect_name()
        self.expect("colon")
        tok = self.peek()
        if tok.kind == "number":
            num = self.next()
            unit = None
            if self.peek().kind == "unit":
                unit = self.next().value
            self.skip_commas()
            return key, ("number", float(num.value), unit)
        if tok.kind == "name":
            namev = self.next().value
            self.skip_commas()
            return key, ("name", namev)
        raise CoffeeSyntaxError("bad value for property %r at line %d" % (key, tok.line))

    def _numeric(self, key, value):
        if value[0] != "number":
            raise CoffeeSyntaxError("property %r must be numeric" % key)
        return (value[1], value[2])


def parse(source):
    """Parse COFFEE source into a ProgramFile AST. Fail-closed."""
    tokens = tokenize(source)
    return _Parser(tokens).parse_file()
