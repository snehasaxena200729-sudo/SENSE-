// The words of the story intro, one entry per camera stop. `x` is where the
// stop sits along the painted world; `dogX` is where the guide dog comes to rest
// (null when it is already in the picture). `tint` colours the walls and floor.
export const STOPS = [
  { id: 'title', x: 0, dogX: -2.15, tint: '#ffffff',
    kicker: 'A story of', heading: 'SENSE',
    text: 'A quiet companion for a home you cannot see.', button: 'Begin the walk' },
  { id: 'knows', x: 14, dogX: 11.85, tint: '#fff3e2',
    kicker: 'Chapter one', heading: 'It knows who is there',
    text: '“Priya is here, on your right.” Sense names only the people you have introduced.', button: 'Walk on' },
  { id: 'detects', x: 28, dogX: null, tint: '#f0f4e4',
    kicker: 'Chapter two', heading: 'It spots obstacles',
    text: '“Careful, a suitcase in front of you, about 5 to 7 feet away.”', button: 'Walk on' },
  { id: 'remembers', x: 42, dogX: 39.85, tint: '#fdebe1',
    kicker: 'Chapter three', heading: 'It remembers',
    text: '“Where are my keys?” On the table, a little to your left.', button: 'Walk on' },
  { id: 'notices', x: 56, dogX: 53.85, tint: '#f0eff6',
    kicker: 'Chapter four', heading: 'It notices',
    text: 'The chair has moved since this morning, and Sense says so before you reach it.', button: 'Walk on' },
  { id: 'guides', x: 70, dogX: 67.85, tint: '#fff0cf',
    kicker: 'Chapter five', heading: 'It guides',
    text: '“Take me to the kitchen.” A few steps straight ahead, then turn right.', button: 'Walk on' },
  { id: 'help', x: 84, dogX: 81.85, tint: '#eae6ee',
    kicker: 'Chapter six', heading: 'It calls for help',
    text: '“Help me.” Your family is told at once, with the room you are in.', button: 'Walk on' },
  { id: 'home', x: 98, dogX: 95.85, tint: '#ffffff',
    kicker: 'You are', heading: 'Home',
    text: 'See what Sense has been looking after.', button: 'Enter dashboard' },
];
