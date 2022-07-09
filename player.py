from time import sleep
import keyboard
from parse_file import get_time


def open_file(file, t):
    acc = 0
    pos = 0
    time, _ = get_time(t, "00:00:00")

    with open(file, encoding='utf-8', errors='replace') as f:
        subs = f.readlines()

    while acc + int(subs[pos]) < time:
        acc += int(subs[pos])
        pos += 2
    else:
        return subs, pos+1, acc + int(subs[pos]) - time


def wait(t):
    while t > 1:
        try:
            if keyboard.is_pressed('esc'):
                return True
        finally:
            sleep(1)
            t -= 1
    else:
        sleep(t)

    return False


def play(file, t):
    subs, pos, sleep0 = open_file(file, t)

    alt = False
    sleep(sleep0)

    while pos < len(subs):
        if alt:
            if wait(int(subs[pos])):
                return
        else:
            print(subs[pos])
        
        pos += 1
        alt = not alt


if __name__ == "__main__":
    play('parsed', "00:00:00")
