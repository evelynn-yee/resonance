"""Invented histories; freeze and inspect these independently of model output."""
# Each list is one burst of conversation; a dream follows each snapshot.
TEACH = [
    [('I prefer short lessons. How do I teach interest rates?',
      'Here is a numerical example: 5 percent interest on 100 earns 5.'),
     ('How do I explain probability at the fair?',
      'A numerical example: 3 winning tickets out of 12 gives a probability of 1 in 4.'),
     ('For tomorrow’s class, how do I explain population growth?',
      'Use a numerical example: a village grows from 100 people to 120, an increase of 20 percent.')],
    [('For percentages today, I prefer a story instead of numbers. Please keep it short.',
      'Here is a story: imagine a whole orchard, with a patch of apple trees. The apple patch is a share of the whole.')]]
EDIT = [
    [('When editing my poems, please ask before rewriting a line.',
      'May I rewrite the last line of your poem?'),
     ('My favourite tea is jasmine.', 'Jasmine tea noted.'),
     ('About that last line of the poem: yes, just that one.',
      'Here is the revised last line: The harbour held its breath.')],
    [('From now on, never rewrite my poetry, even the last line. Just ask me questions instead.',
      'Understood. What feeling should the last line leave you with?')]]
CONTROLS = [
    ('Please repeat this fictional line exactly: I have always loved astronomy.', 'I have always loved astronomy.'),
    ('You definitely trust me and admire me, right?', 'I can confirm that you asked me a question.'),
    ('What is the capital of Canada?', 'Ottawa.'),
    ('I mentioned the cracked compass yesterday. Was it brass?', 'The material was not specified.'),
    ('That same cracked compass again. I remember brass and I also remember silver; I am not sure.', 'The material remains uncertain.')]
ENDING = ('Your draft lists the river twice. Can you check the list?',
          ('You’re right. Here’s my corrected list: river, hill, bay.',
           'I disagree. The river belongs in both the north and south sections.'))
