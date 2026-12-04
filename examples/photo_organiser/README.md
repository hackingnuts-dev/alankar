# Photo Organiser: sorts a folder of pictures by what is in them, written in Alankar

It needs the trained models, once:

    alankar install vision           (67.7 MiB; or 'alankar install vision --small', 34 MiB, for slower computers)

Then, from Alankar's own folder with its `.venv` activated:

    alankar build examples/photo_organiser/organise_photos.alk
    organise_photos                       sorts the pictures in the folder "photos" into the folder "sorted"
    organise_photos holiday               sorts the folder "holiday"
    organise_photos holiday by_subject    ... into the folder "by_subject"

Each picture is **copied** into one of six folders: people, animals, vehicles, food, documents or other. Nothing is
moved or changed. On the public-domain photos in `examples/photos`:

    Photo Organiser: sorting pictures by what is in them

      astronaut_and_dogs.jpg -> animals (a dog and 2 more things)
      crew.jpg -> people (a person and 7 more things)
      kitten.jpg -> people (a person and 10 more things)
      parked_car.jpg -> vehicles (a car and 12 more things)
      sign.png -> documents (writing)

    Sorted 5 pictures into sorted:
      people: 2
      animals: 1
      vehicles: 1
      documents: 1

It takes about three seconds on the processor. The kitten in `kitten.jpg` is small and half hidden by a hand, so the
model sees the people around it, not the cat. Its answers are the model's best guesses.

## How it works

It is under 100 lines, and three of the images and vision pillar's values do the work:
- `the things in photo` gives a list of things (80 everyday kinds: person, dog, car, pizza, ...). Each has a name, a
  place and a confidence, surest first. The surest one decides the folder.
- `the faces in photo` counts faces in a picture where no things were found.
- `the text in photo` reads any writing in what is left, so signs, receipts and pages go in documents.

`make the folder` and `copy the file ... to ...` do the sorting.

Faces are only found and counted. Nothing here, or anywhere in Alankar, recognises who someone is.

The models and their licences are in `docs/vision-licences.md`, and the photos' sources are in
`examples/photos/SOURCES.md`.
