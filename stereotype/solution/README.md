## `stereotype` -- an autostereogram made out of colorful 0s and 1s

Let's be honest, this challenge mostly exists because of the pun :-P

If you are able to diverge (or cross) your eyes in a controlled manner on demand, then solving this challenge should be a simple matter of doing so and reading the message that pops out in 3D in your brain. From my own testing, it's easiest to view at 100% to 200% zoom where you can only see a portion of the very wide image at a time. Then scrolling the image horizontally you can read out the text.

If you don't have working stereo vision or for some reason can't get your eyes + brain to solve the challenge for you, it's trivial to solve graphically instead.

Duplicate the image into another layer, set the layer blending mode to difference. This will result in an all black image. Then slide the top layer to the right until the message is revealed.

Layer difference:
![gimp](gimp.png)

Sliding top layer 100 pixels to the right reveals the floating text layer.
![slide 100](slide_100.png)

Sliding top layer 110 pixels to the right reveals the background layer.
![slide 110](slide_110.png)

