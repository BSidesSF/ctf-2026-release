FROM debian:bookworm

RUN apt-get update -y && \
    apt-get install -y socat python3

# The current user
RUN useradd -r ctf -u 1000

# This is where everything lives
ENV APP_HOME=/home/ctf

# Set up the directory
RUN mkdir $APP_HOME
RUN chown ctf:ctf $APP_HOME
WORKDIR $APP_HOME

# Copy up the binary
COPY src/banner.txt src/flag_tokens.txt src/tc_demo.py src/tokencrypt.py src/start.sh $APP_HOME/
RUN chown root:root $APP_HOME/*
RUN chmod 755 $APP_HOME/start.sh
RUN chmod 444 $APP_HOME/flag_tokens.txt

# Switch to our user
USER 1000

EXPOSE 1616

# Start server
ENTRYPOINT ["socat", "TCP-LISTEN:1616,reuseaddr,fork", "EXEC:'/home/ctf/start.sh',pty,stderr,setsid,sane"]

# You can build and start a testing copy of this container with something like:
# docker buildx build . --progress=plain -t test && docker run --rm -it -p 1616:1616 test

# Once built and started, you can connect to the service to test with something like:
# socat STDIO,raw,echo=0,escape=0x03 TCP:localhost:1616

