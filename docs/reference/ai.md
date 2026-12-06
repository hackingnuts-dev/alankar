---
title: "Reference: AI and networks"
order: 13
description: "Asking an AI, and networks that learn"
generated: true
---

# AI and networks

Asking an AI, and networks that learn.

*Made from the pattern table, `alankar/patterns/core.patterns`, by `python -m alankar.tools.reference`. Don't edit it by hand: change the table and run that again. A test checks it is up to date.*

Sentences on this page: [ai](#ai), [network](#network), [train](#train), [save](#save), [consult](#consult).

## ai

Asks the AI a question (or gives it a job, such as "Write a short poem about rain"), and gives its answer, as text, a name ("and call it ..."; without that, it is called answer). It uses OpenRouter, with the key in the OPENROUTER_API_KEY setting of the computer the program runs on, and a free model unless the ALANKAR_AI_MODEL setting names another. No key, no internet, or a refusal is a failure (see "try to"). The answer takes a while: "start asking the AI ..., and meanwhile:" does other steps while it comes.

Examples:

```alankar fragment
ask the AI "What is the capital of France?" and call it capital
ask the AI question
```

Every way to write it (the first is the usual one):

- `ask the ai {value} and call it {name}`
- `ask the ai {value}`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## network

Makes a neural network: something that learns to give the right answer from examples, instead of being told the steps. "with layers of 784, 128 and 10" says how many numbers it takes in (784: the grey dots of a 28 by 28 picture), the size of each layer in between (128), and how many answers it chooses from (10: the digits 0 to 9). It runs on the computer's NVIDIA graphics card, through LibTorch (PyTorch's C++ core, which "alankar install ai" gets); on a computer without one it runs on the processor, more slowly, and says so. "load the network from digits.net and call it reader" brings back a network saved with "save".

Examples:

```alankar fragment
create a network called reader with layers of 784, 128 and 10
load the network from digits.net and call it reader
```

Every way to write it (the first is the usual one):

- `create a network called {name} with layers of {value}`
- `load the network from {file} and call it {name}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## train

Teaches a network from a data set ("the handwritten digits for training", or "a data set from rows and answers"). Each time, it goes through every example in a new random order, 64 at a time, changing itself a little to get them right more often; more times usually means more right answers, up to a point. ", showing progress" writes how it is doing after each time.

Examples:

```alankar fragment
train reader on training 5 times
train reader on training 3 times, showing progress
```

Every way to write it (the first is the usual one):

- `train {name} on {name} {value} times, showing progress`
- `train {name} on {name} {value} times`
- `train {name} on {name} once, showing progress`
- `train {name} on {name} once`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## save

Saves a network, with everything it has learned, in a file, so a later program can "load the network from" it instead of training it again. With a sound (the signals pillar), it saves the sound as a WAV file: 16 bits, one channel, at the sound's own rate, which any sound program can open. With a picture (the images and vision pillar), it saves it as a PNG, JPEG or BMP file, as its name's ending says; a changed picture can be saved straight away ("save photo in grey to "grey.jpg"").

Examples:

```alankar fragment
save reader to digits.net
save clip to "clip.wav"
save photo in grey to "grey.jpg"
```

Every way to write it (the first is the usual one):

- `save {name} to {file}`
- `save {value} to {file}`

Gaps: `{file}` is a file name: notes.txt, "my notes.txt", or a name holding one; `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.

## consult

Asks a network which answer it gives, as a whole number counted from 0 (for the handwritten digits, the digit itself), called answer unless "and call it" says otherwise. "about the picture "seven.png"" gives it a picture (a PNG, JPEG, BMP or GIF file), made grey and the size the network takes (28 by 28 for 784 numbers); dark writing on light paper is turned round to light on dark, as the handwritten digits are. Otherwise give it a list of numbers, as many as it takes.

Examples:

```alankar fragment
ask reader about the picture "seven.png" and call it guess
ask reader about numbers
```

Every way to write it (the first is the usual one):

- `ask {name} about the picture {value} and call it {name}`
- `ask {name} about the picture {value}`
- `ask {name} about {value} and call it {name}`
- `ask {name} about {value}`

Gaps: `{name}` is one name; `{value}` is a value: quoted text, a number, a name, or maths with them.
