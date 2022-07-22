from generator import Generator
import tkinter as tk

class Display:
    def __init__(self, generator: Generator, root:tk.Tk):
        self._gen = generator
        self._root = root
        self._columns = root.winfo_width() // generator.get_width()
        self._rows = root.winfo_height() // generator.get_height()
        self._osd = [[] for _ in range(self._columns)]

    def play(self):
        batch = self._gen.gen_batch()
        self._shift(len(batch))

        for i, x in enumerate(batch):
            x[0].grid(row=i//self._columns, column=i % self._columns)
            x[1].place(relx=0.5, rely=0.5, anchor=tk.CENTER)
            
            self._osd[i % self._columns].append(x)

        self._root.update()

    def _get_offsets(self, long):
        result = []
        for i in range(self._columns):
            result.append(long // self._columns + int(long % self._columns > i))

        return result

    def _shift(self, long):
        offsets = self._get_offsets(long)
        
        for column, off in zip(self._osd, offsets):
            i = 0
            while i < len(column):
                row = column[i][0].grid_info()['row']
                col = column[i][0].grid_info()['column']

                if row + off < self._rows:
                    column[i][0].grid(row=row+off, column=col)
                    i += 1
                else:
                    column[i][0].destroy()
                    column[i][1].destroy()
                    column.pop(i)
