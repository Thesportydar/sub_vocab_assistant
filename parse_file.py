import re
import numpy as np
import googletrans
from googletrans import Translator


def get_time(line, prev):
    timestamps = [[6, 8, 1], [3, 5, 60], [0, 2, 3600]]
    time = 0

    for start, end, mod in timestamps:
        time += (int(line[start:end]) - int(prev[start:end]))*mod

    return time, line[:8]


def get_dict(file, encode='utf-8'):
    with open(file, encoding=encode) as f:
        lines = f.writelines()

    dictionary = {}
    for l in lines:
        key, value = l[:-1].split(', ')
        dictionary[key] = value

    return dictionary


PATTERN = r'<i>|</i>|[!"#$%&()*+,-./:;<=>?@[\]^_`{|}~0-9]'
POST_COMPOSED = ["out", "in", "up", "down", "on", "off", "into",
                 "back", "is", "are", "am"]
PRE_COMPOSED = ["to"]
TO_DELETE = ["this", "the", "these", "right", "our", "they", "that", "both",
             "bad", "dramatic", "been", "don't", "how", "know", "and", "than",
             "it's", "you"]


def translate_line(text, dictionary=None, updates: dict = None, src='en', dest='en'):
    def parse(s: str):
        result = s.lower()
        result = result.encode('ascii', 'ignore').decode()
        result = re.sub('\n', " ", result)
        result = re.sub(PATTERN, '', result)
        result = re.sub(' +', ' ', result)
        return result.strip()

    words = parse(text).split(" ")
    translator = Translator()

    packet = [[1, POST_COMPOSED, lambda arr, x: " ".join(arr[x-1:x+1])],
              [0, PRE_COMPOSED, lambda arr, x: " ".join(arr[x:x+2])],
              [0, TO_DELETE.append(dont_translate), lambda arr, x: ""]]

    for j, comp, func in packet:
        for i in range(j, len(words)):
            if words[i] in comp:
                words[i] = func(words, i)

    for i in range(len(words)):
        if len(words[i]) < 3:
            words[i] = ""

    unique = np.unique(np.array(words))[1:]

    result = []
    for x in unique:
        try:
            aux = dictionary.get(x)

            if aux is None:
                aux = updates.get(x)

            if aux is None:
                trad = translator.translate(x, src=src, dest=dest).text
                updates[x] = trad

            result.append([x, trad if aux is None else aux])

        except Exception:
            result.append([x, "None"])

    return result


def parser(file, output='parsed', encode='utf-8', dic=None):
    with open(file) as f:
        raw = f.readlines()

    switch = 0
    prev = "00:00:00"
    i = 0
    to_trans = ""
    f = open(output, 'w', encoding=encode)

    if dic != None:
        dictionary = get_dict(dic)

    while i < len(raw):
        if switch == 0:
            switch += 1
        elif switch == 1:
            time, prev = get_time(raw[i], prev)
            f.write(str(time) + '\n')
            switch += 1
        elif raw[i] != '\n':
            to_trans += raw[i]
        else:
            for x in translate_line(to_trans):
                f.write(x[0] + " -> " + x[1] + ", ")
            f.write('\n')

            switch = 0
            to_trans = ""
        i += 1
    f.close()


if __name__ == "__main__":
    parser('test.srt', 'test')
