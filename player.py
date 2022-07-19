from time import sleep
import keyboard
from parse_file import get_time
from matplotlib.animation import FuncAnimation
from display import Display
from generator import Generator
from matplotlib import pyplot as plt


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


class Wait():
    def __init__(self, times):
        self._times = times
        self._index = 1

    def __call__(self):
        if self._index >= len(self._times):
            raise KeyboardInterrupt

        t = self._times[self._index]
        self._index += 1

        while t > 1:
            if keyboard.is_pressed('esc'):
                raise KeyboardInterrupt
            sleep(1)
            t -= 1
        else:
            sleep(t)


def main(file, t):
    subs, times, pos, sleep0 = open_file(file, t)
    gen = Generator(subs)
    wait = Wait(times)
    display = Display(gen, wait)

    def animate(i):
        display.play()

    sleep(sleep0)
    anim = FuncAnimation(display.get_figure(), animate, interval=0)
    plt.show()


if __name__ == "__main__":
    main('test', "00:00:00")
