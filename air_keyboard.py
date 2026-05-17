import cv2
import mediapipe as mp
import time
import math
import argparse
import json
from pathlib import Path

DEFAULT_SETTINGS = {
    "camera": 0,
    "key_size": 60,
    "key_gap": 40,
    "key_color": "#ff00ff",
    "hover_color": "#00ff00",
    "text_color": "#ffffff",
    "pointer_color": "#00ffff",
    "click_distance": 40,
    "click_delay": 0.5,
    "show_landmarks": False,
}


def hex_to_bgr(value):
    value = value.strip().lstrip("#")
    if len(value) != 6:
        return (255, 0, 255)
    r = int(value[0:2], 16)
    g = int(value[2:4], 16)
    b = int(value[4:6], 16)
    return (b, g, r)


def load_settings():
    parser = argparse.ArgumentParser(description="Air Keyboard")
    parser.add_argument("--settings", default="settings.json")
    args = parser.parse_args()

    settings = DEFAULT_SETTINGS.copy()
    settings_path = Path(args.settings)
    if settings_path.exists():
        with settings_path.open("r", encoding="utf-8") as file:
            settings.update(json.load(file))
    return settings


settings = load_settings()

# Camera
cap = cv2.VideoCapture(int(settings["camera"]))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

# MediaPipe Setup
mpHands = mp.solutions.hands
hands = mpHands.Hands(min_detection_confidence=0.7)
mpDraw = mp.solutions.drawing_utils

# Keyboard Layout
keys = [["Q","W","E","R","T","Y","U","I","O","P"],
        ["A","S","D","F","G","H","J","K","L"],
        ["Z","X","C","V","B","N","M"],
        ["SPACE", "BACK"]]

finalText = ""
lastClickTime = 0

class Button():
    def __init__(self, pos, text, size):
        self.pos = pos
        self.size = size
        self.text = text

buttonList = []
key_color = hex_to_bgr(settings["key_color"])
hover_color = hex_to_bgr(settings["hover_color"])
text_color = hex_to_bgr(settings["text_color"])
pointer_color = hex_to_bgr(settings["pointer_color"])
click_distance = int(settings["click_distance"])
click_delay = float(settings["click_delay"])
window_name = "Air Keyboard"

cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
cv2.resizeWindow(window_name, 960, 720)


def key_units(key):
    if key == "SPACE":
        return 5
    if key == "BACK":
        return 2
    return 1


def key_output(key, text):
    if key == "SPACE":
        return text + " "
    if key == "BACK":
        return text[:-1]
    return text + key


def draw_button(img, button, fill_color, key_size, font_scale, font_thickness):
    x, y = button.pos
    w1, h1 = button.size
    cv2.rectangle(img, (x, y), (x + w1, y + h1), fill_color, cv2.FILLED)

    text_size, _ = cv2.getTextSize(
        button.text,
        cv2.FONT_HERSHEY_PLAIN,
        font_scale,
        font_thickness,
    )
    text_x = x + int((w1 - text_size[0]) / 2)
    text_y = y + int((h1 + text_size[1]) / 2)
    cv2.putText(
        img,
        button.text,
        (text_x, text_y),
        cv2.FONT_HERSHEY_PLAIN,
        font_scale,
        text_color,
        font_thickness,
    )


def build_keyboard(frame_width, frame_height):
    display_scale = max(0.8, frame_width / 640)
    requested_key_size = int(settings["key_size"] * display_scale)
    requested_gap = int(settings["key_gap"] * display_scale)
    margin_x = 20
    start_y = int(40 * display_scale)
    max_row_units = max(sum(key_units(key) for key in row) for row in keys)
    max_keys_in_row = max(len(row) for row in keys)

    available_width = frame_width - (margin_x * 2)
    fitted_gap = min(requested_gap, int(18 * display_scale))
    fitted_key_size = min(
        requested_key_size,
        int((available_width - (fitted_gap * (max_keys_in_row - 1))) / max_row_units),
    )
    fitted_key_size = max(int(36 * display_scale), fitted_key_size)
    key_step = fitted_key_size + fitted_gap

    buttons = []
    for row_index, row in enumerate(keys):
        row_width = (sum(key_units(key) for key in row) * fitted_key_size) + ((len(row) - 1) * fitted_gap)
        start_x = max(5, int((frame_width - row_width) / 2))
        x = start_x
        for key_index, key in enumerate(row):
            y = start_y + (key_step * row_index)
            button_width = key_units(key) * fitted_key_size
            buttons.append(Button([x, y], key, [button_width, fitted_key_size]))
            x += button_width + fitted_gap

    text_panel_y = start_y + (len(keys) * key_step) + int(15 * display_scale)
    text_panel_y = min(text_panel_y, frame_height - int(80 * display_scale))
    font_scale = max(1.1, fitted_key_size / 30)
    font_thickness = max(2, fitted_key_size // 28)
    return buttons, fitted_key_size, text_panel_y, font_scale, font_thickness


def resize_to_window(img):
    try:
        _, _, window_width, window_height = cv2.getWindowImageRect(window_name)
    except cv2.error:
        return img

    if window_width < 100 or window_height < 100:
        return img

    return cv2.resize(img, (window_width, window_height), interpolation=cv2.INTER_LINEAR)

while True:
    success, img = cap.read()
    if not success:
        print("Camera not working")
        break

    img = cv2.flip(img, 1)
    img = resize_to_window(img)
    h, w, c = img.shape
    buttonList, key_size, text_panel_y, font_scale, font_thickness = build_keyboard(w, h)
    imgRGB = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    results = hands.process(imgRGB)

    # Draw Keyboard
    for button in buttonList:
        draw_button(img, button, key_color, key_size, font_scale, font_thickness)

    if results.multi_hand_landmarks:
        for handLms in results.multi_hand_landmarks:
            if settings["show_landmarks"]:
                mpDraw.draw_landmarks(img, handLms, mpHands.HAND_CONNECTIONS)

            index_tip = handLms.landmark[8]
            thumb_tip = handLms.landmark[4]

            cx, cy = int(index_tip.x * w), int(index_tip.y * h)
            tx, ty = int(thumb_tip.x * w), int(thumb_tip.y * h)

            cv2.circle(img, (cx, cy), 10, pointer_color, cv2.FILLED)

            for button in buttonList:
                x, y = button.pos
                w1, h1 = button.size

                if x < cx < x+w1 and y < cy < y+h1:
                    draw_button(img, button, hover_color, key_size, font_scale, font_thickness)

                    distance = math.hypot(tx-cx, ty-cy)

                    if distance < click_distance:
                        currentTime = time.time()
                        if currentTime - lastClickTime > click_delay:
                            finalText = key_output(button.text, finalText)
                            lastClickTime = currentTime
                            print(finalText)

    # Display typed text
    panel_height = max(70, int(key_size * 1.1))
    cv2.rectangle(img, (20,text_panel_y), (w - 20,text_panel_y + panel_height), (0,0,0), cv2.FILLED)
    cv2.putText(img, finalText, (30,text_panel_y + int(panel_height * 0.72)),
                cv2.FONT_HERSHEY_PLAIN, max(2, key_size / 20), (255,255,255), 3)

    cv2.imshow(window_name, img)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
