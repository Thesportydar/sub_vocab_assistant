import re
import numpy as np
import googletrans
from googletrans import Translator
from datetime import datetime


def get_time(line, prev):
    timestamps = [[6, 8, 1], [3, 5, 60], [0, 2, 3600]]
    time = 0

    for start, end, mod in timestamps:
        time += (int(line[start:end]) - int(prev[start:end]))*mod

    return time, line[:8]


def get_dict(file, encode='utf-8'):
    with open(file, encoding=encode) as f:
        lines = f.readlines()

    dictionary = {}
    for l in lines:
        key, value = l[:-1].split(', ')
        dictionary[key] = value

    return dictionary


def write_dict(file, updates: dict, encode='utf-8'):
    with open(file, 'a', encoding=encode) as f:
        for key, value in updates.items():
            f.write(key + ', ' + value + '\n')


class LineTranslator:
    pattern = r'<i>|</i>|[!"#$%&()*+,-./:;<=>?@[\]^_`{|}~0-9]'
    post_composed = ["out", "in", "up", "down", "on", "off", "into",
                     "back", "is", "are", "am"]
    pre_composed = ["to"]
    to_delete = ["this", "the", "these", "right", "our", "they", "that",
                 "both", "bad", "dramatic", "been", "don't", "how", "know",
                 "and", "than", "it's", "you"]

    def __init__(self, dictionary=None, updates=None, src='en', dest='es',
                 dont_translate=[]):
        self.dictionary = dictionary
        self.updates = updates
        self.src = src
        self.dest = dest
        self.translator = Translator()
        self.dont_translate = dont_translate

    def get_pack(self):
        return [[1, LineTranslator.post_composed,
                 lambda arr, x: " ".join(arr[x-1:x+1])],
                [0, LineTranslator.pre_composed,
                 lambda arr, x: " ".join(arr[x:x+2])],
                [0, LineTranslator.to_delete + self.dont_translate,
                 lambda arr, x: ""]]

    @staticmethod
    def __parse(s):
        result = s.lower()
        result = result.encode('ascii', 'ignore').decode()
        result = re.sub('\n', " ", result)
        result = re.sub(LineTranslator.pattern, '', result)
        result = re.sub(' +', ' ', result)
        return result.strip()

    def clean_words(self, words):
        for j, comp, func in self.get_pack():
            for i in range(j, len(words)):
                if words[i] in comp:
                    words[i] = func(words, i)

        for i in range(len(words)):
            if len(words[i]) < 3:
                words[i] = ""

        return np.unique(np.array(words))[1:]

    def translate(self, x):
        return self.translator.translate(x, src=self.src, dest=self.dest).text

    def translate_line(self, text):
        words = LineTranslator.__parse(text).split(" ")
        unique = self.clean_words(words)

        result = []
        for x in unique:
            try:
                aux = self.dictionary.get(x)

                if aux is None:
                    trad = self.translate(x)
                    self.updates[x] = trad
                    self.dictionary[x] = trad

                result.append([x, trad if aux is None else aux])

            except Exception:
                result.append([x, "None"])

        return result


def parser(file, output='parsed', encode='utf-8', dic=None, head=-1, tail=0):
    with open(file) as f:
        raw = f.readlines()

    file_output = open(output, 'w', encoding=encode)
    dictionary = get_dict(dic) if dic is not None else None
    updates = {}
    translator = LineTranslator(dictionary, updates)

    prev = "00:00:00"
    to_trans = ""
    switch = 0

    if head == -1:
        head = len(raw)

    for i in range(tail, head):
        if switch == 0:
            switch += 1
        elif switch == 1:
            time, prev = get_time(raw[i], prev)
            file_output.write(str(time) + '\n')
            switch += 1
        elif raw[i] != '\n':
            to_trans += raw[i]
        else:
            for x in translator.translate_line(to_trans):
                file_output.write(x[0] + " -> " + x[1] + ", ")
            file_output.write('\n')

            switch = 0
            to_trans = ""

    file_output.close()

    if dic is not None:
        write_dict(dic, updates, encode=encode)


if __name__ == "__main__":
    start_prog = datetime.now()

    parser('subs', 'test', dic='dict')

    end_prog = datetime.now()
    print(f"Tiempo de traduccion del programa:\n{end_prog - start_prog}")
