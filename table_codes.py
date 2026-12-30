"""Printable menu and Wi-Fi QR codes with an unobstructed quiet zone."""
from io import BytesIO

from qrcode import QRCode
from qrcode.constants import ERROR_CORRECT_Q
from qrcode.exceptions import DataOverflowError
from qrcode.image.svg import SvgPathFillImage


def menu_code(text):
    code = QRCode(error_correction=ERROR_CORRECT_Q, border=4, box_size=32)
    code.add_data(text.encode("utf-8"))
    try:
        code.make(fit=True)
    except DataOverflowError as error:
        raise ValueError("The public menu URL is too long for a QR code.") from error
    return code


def qr_svg(text):
    return menu_code(text).make_image(image_factory=SvgPathFillImage).to_string().decode("utf-8")


def qr_png(text):
    stream = BytesIO()
    menu_code(text).make_image().save(stream, format="PNG")
    return stream.getvalue()


def wifi_svg(name, password):
    """Encode the standard Wi-Fi join payload, preserving literal network credentials."""
    def escape(value):
        return "".join("\\" + char if char in '\\;,:"' else char for char in value)

    security = "WPA" if password else "nopass"
    fields = f"T:{security};S:{escape(name)};"
    if password:
        fields += f"P:{escape(password)};"
    code = QRCode(border=4)
    code.add_data("WIFI:" + fields + ";")
    return code.make_image(image_factory=SvgPathFillImage).to_string()
