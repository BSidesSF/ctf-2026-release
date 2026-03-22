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

If you specify a random `user_id` value you will get another error, 
```
Unauthorized.
```

Viewing the cookies set by the website, you will notice that you have a `user_id` cookie. That cookie stores the SHA1 hash of your numeric user ID, while the debug endpoint still expects the raw integer ID in the query string. Since the IDs are simple integers, you can recover the original value by brute-forcing SHA1 over a small range and then request `/debug/game-state?user_id=<numeric_user_id>`.
```
{"character_index":15,"character_name":"Christian","character_show":"Moulin Rouge!","user_id":1}
```

If you submit this as your guess, you will receive the flag. 
