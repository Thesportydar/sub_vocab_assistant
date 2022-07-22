from time import sleep
import keyboard
from parse_file import get_time
from display import Display
from generator import Generator
import tkinter as tk


def open_file(file, t):
    acc = 0
    pos = 0
    time, _ = get_time(t, "00:00:00")

    alt = False
    subs = []
    times = []

    with open(file, encoding='utf-8', errors='replace') as f:
        for line in f.readlines():
            if alt:
                subs.append(line)
            else:
                times.append(int(line))

            alt = not alt

    while acc + int(times[pos]) < time:
        acc += int(subs[pos])
        pos += 1
    else:
        return subs, times, pos, acc + int(times[pos]) - time


def wait(t):
    while t > 0.2:
        if keyboard.is_pressed('esc'):
            raise KeyboardInterrupt
        sleep(0.2)
        t -= 0.2
    else:
        sleep(t)


def main(file, t):
    subs, times, pos, sleep0 = open_file(file, t)
    root = tk.Tk()
    root.geometry("800x600")
    root.title("Subtitle Vocabulary Assistant")
    root.update()

    gen = Generator(subs, root, wxh=(200, 100))
    display = Display(gen, root)

    for t in times:
        wait(t)
        display.play()


if __name__ == "__main__":
    main('test', "00:00:00")
