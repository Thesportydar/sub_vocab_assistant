from generator import Generator
import tkinter as tk

class Display:
    def __init__(self, generator: Generator, root:tk.Tk):
        self._gen = generator
        self._root = root
        self._osd = []
        self._columns = root.winfo_width() // generator.get_width()
        self._rows = root.winfo_height() // generator.get_height()

    def play(self):
        self._osd = self._gen.gen_batch() + self._osd
        self._osd = self._osd[:self._rows*self._columns]
        i, j = 0, 0

        while i < self._rows and (i*self._columns)+j < len(self._osd):
            while j < self._columns and (i*self._columns)+j < len(self._osd):
                self._osd[i*self._columns+j][0].grid(row=i, column=j)
                self._osd[i*self._columns+j][1].place(relx=0.5, rely=0.5, anchor=tk.CENTER)
                # print(f'numero {i*self._columns + j} en pos {i}x{j}')

                j += 1
            i += 1
            j = 0

        self._root.update()
