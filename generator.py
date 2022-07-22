from math import ceil
import re
import tkinter as tk
from time import sleep


class Generator:
    COLORS = ['#ff8fc7', '#32aff8', '#fa374c', '#7422d2', '#40ff00', '#ffcf00', '#1696f6', '#b3ff81', '#00cf76', '#f6f2e0', '#ec23ff', '#f60814', '#fb3774']

    def __init__(self, data, master, wxh=(5,5)):
        self._data = data
        self._master = master
        self._i = 0
        self._width = wxh[0]
        self._height = wxh[1]

    def gen_batch(self):
        result = []
        for i, x in enumerate(self._get_data()):
            color = Generator.COLORS[(self._i+i) % len(Generator.COLORS)]

            frame = tk.Frame(self._master, width=self._width,
                height=self._height, bg=color)

            label = tk.Label(frame, text=x, bg=color)
            result.append((frame, label))

        self._i += 1
        return result

    def _get_data(self):
        result = []
        for x in self._data[self._i].split(", ")[:-1]:
            result.append(re.sub(" -> ", "\n\n", x))

        return result

    def get_width(self):
        return self._width

    def get_height(self):
        return self._height


if __name__ == "__main__":
    text = ["doing -> haciendo, exactly -> exactamente, exactly is -> exactamente es, going -> yendo, going on -> con, going on in -> pasando, hawkins -> Hawkins, killings -> asesinatos, mean -> significar, what -> qué, what's -> qué, \n"]

    root = tk.Tk()
    root.geometry("800x600")

    gen = Generator(text, root, wxh=(200, 100))
    batch = gen.gen_batch()

    batch[0][0].grid(row=0, column=0)
    batch[0][1].place(relx=0.5, rely=0.5, anchor=tk.CENTER)

    root.update()
    sleep(5)
