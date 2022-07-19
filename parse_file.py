from datetime import datetime
from line_translator import LineTranslator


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


def process_subs(file, output='parsed', encode='utf-8', dic=None, head=-1):
    # open subtitles file
    with open(file) as f:
        raw = f.readlines()

    output_file = open(output, 'w', encoding=encode)
    translator = LineTranslator(get_dict(dic) if dic is not None else {})

    prev = "00:00:00"
    to_trans = ""
    i = 1

    if head < 0:
        head = len(raw)

    while i < head:
        time, prev = get_time(raw[i], prev)
        output_file.write(str(time) + '\n')
        i += 1

        while i < head and raw[i] != '\n':
            to_trans += raw[i]
            i += 1
        else:
            for x in translator.translate_line(to_trans):
                output_file.write(x[0] + " -> " + x[1] + ", ")
            output_file.write('\n')

            to_trans = ""
            i += 2

    output_file.close()
    if dic is not None:
        write_dict(dic, translator.updates, encode=encode)


if __name__ == "__main__":
    start_prog = datetime.now()

    process_subs('subs', 'test', dic='dict')

    end_prog = datetime.now()
    print(f"Tiempo de traduccion del programa:\n{end_prog - start_prog}")
