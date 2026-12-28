"""Encode short table links as QR Model 2, version 5-L, byte mode."""

SIZE = 37
DATA_CODEWORDS = 108
ECC_CODEWORDS = 26
FORMAT = 0x77C4  # Error correction L and mask pattern 0.


def multiply(left, right):
    product = 0
    while right:
        if right & 1:
            product ^= left
        right >>= 1
        left <<= 1
        if left & 0x100:
            left ^= 0x11D
    return product


def codewords(payload):
    bits = f"0100{len(payload):08b}" + "".join(f"{value:08b}" for value in payload) + "0000"
    data = [int(bits[index:index + 8], 2) for index in range(0, len(bits), 8)]
    data.extend(0xEC if index % 2 == 0 else 0x11 for index in range(DATA_CODEWORDS - len(data)))
    generator = [1]
    root = 1
    for _ in range(ECC_CODEWORDS):
        generator = [*generator, 0]
        for index in range(len(generator) - 1, 0, -1):
            generator[index] ^= multiply(generator[index - 1], root)
        root = multiply(root, 2)
    remainder = [0] * ECC_CODEWORDS
    for value in data:
        factor = value ^ remainder[0]
        remainder = remainder[1:] + [0]
        for index, coefficient in enumerate(generator[1:]):
            remainder[index] ^= multiply(coefficient, factor)
    return data + remainder


def matrix(payload):
    grid = [[None] * SIZE for _ in range(SIZE)]
    for x, y in ((3, 3), (SIZE - 4, 3), (3, SIZE - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if 0 <= x + dx < SIZE and 0 <= y + dy < SIZE:
                    grid[y + dy][x + dx] = max(abs(dx), abs(dy)) not in (2, 4)
    for index in range(8, SIZE - 8):
        grid[6][index] = grid[index][6] = index % 2 == 0
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            grid[30 + dy][30 + dx] = max(abs(dx), abs(dy)) != 1
    first = [(8, y) for y in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(x, 8) for x in range(5, -1, -1)]
    second = [(SIZE - 1 - i, 8) for i in range(8)] + [(8, SIZE - 15 + i) for i in range(8, 15)]
    for index, ((x1, y1), (x2, y2)) in enumerate(zip(first, second)):
        grid[y1][x1] = grid[y2][x2] = bool((FORMAT >> index) & 1)
    grid[SIZE - 8][8] = True
    data = iter(bit == "1" for byte in codewords(payload) for bit in f"{byte:08b}")
    right = SIZE - 1
    upwards = True
    while right > 0:
        if right == 6:
            right = 5
        for y in range(SIZE - 1, -1, -1) if upwards else range(SIZE):
            for x in (right, right - 1):
                if grid[y][x] is None:
                    grid[y][x] = next(data, False) ^ ((x + y) % 2 == 0)
        upwards = not upwards
        right -= 2
    return grid


def qr_svg(text):
    payload = text.encode("utf-8")
    if len(payload) > 106:
        from qrcode import QRCode
        from qrcode.image.svg import SvgPathFillImage
        code = QRCode(border=4)
        code.add_data(payload)
        return code.make_image(image_factory=SvgPathFillImage).to_string().decode("utf-8")
    path = "".join(f"M{x + 4} {y + 4}h1v1h-1z"
                   for y, row in enumerate(matrix(payload)) for x, module in enumerate(row) if module)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 45 45" shape-rendering="crispEdges">'
            f'<rect width="45" height="45" fill="#fff"/><path d="{path}" fill="#000"/></svg>')

def wifi_svg(name, password):
    """Encode the standard Wi-Fi join payload, preserving literal network credentials."""
    from qrcode import QRCode
    from qrcode.image.svg import SvgPathFillImage

    def escape(value):
        return "".join("\\" + char if char in '\\;,:"' else char for char in value)

    security = "WPA" if password else "nopass"
    fields = f"T:{security};S:{escape(name)};"
    if password:
        fields += f"P:{escape(password)};"
    code = QRCode(border=4)
    code.add_data("WIFI:" + fields + ";")
    return code.make_image(image_factory=SvgPathFillImage).to_string()
