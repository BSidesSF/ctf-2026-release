# Automated solution
Run:
```
python3 solution.py <challenge_url>
```

Example:
```
python3 solution.py http://127.0.0.1:8000
```

# Walkthrough
1. Register and log in with a new user.
2. Start the first game round and submit an intentionally wrong guess.
3. Use the revealead answer as guessed in a new round. 
4. Once the random round picks that same character, the guess is correct and the flag is revealed.

Because the server chooses a random character each new round, this is a probabilistic loop that eventually wins.

