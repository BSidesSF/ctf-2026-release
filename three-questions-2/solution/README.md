# Testing the challenge
To test the challenge,
```
python3 solution.py <challenge_url>
```

# Walkthrough 
This is a simple IDOR challenge, if you view source you will notice that there is a helpful comment, 
```
<!-- debug endpoints: /debug/game-state?... -->
```

Another hint is the robots.txt file, 
```
User-agent: *
Disallow: /debug/

```

These both hint at `/debug/` being useful in figuring out the character's identity. If you try to navigate to `/debug/game-state` you will get an error, 

```
Missing user_id.
```

If you specify a random `user_id` you will get another error, 
```
Unauthorized.
```

Viewing the cookies set by the website, you will notice that you have a `user_id` cookie. Putting this all together, if you send a request to `/debug/game-state?user_id=<user_id>` you can reveal the character.
```
{"character_index":4,"character_name":"The Phantom","character_show":"The Phantom of the Opera","user_id":1}
```

If you submit this as your guess, you will receive the flag. 
