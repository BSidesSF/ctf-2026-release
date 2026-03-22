FROM debian:bookworm

RUN apt-get update -y && \
    apt-get install -y socat

# The current user
RUN useradd -r ctf -u 1000

# This is where everything lives
ENV APP_HOME=/home/ctf

# The binary name
ENV BIN_NAME=ffpro

# Set up the directory
RUN mkdir $APP_HOME
RUN chown ctf:ctf $APP_HOME
WORKDIR $APP_HOME

# Copy up the binary
COPY src/$BIN_NAME $APP_HOME/$BIN_NAME
RUN chown root:root $APP_HOME/$BIN_NAME
RUN chmod 0755 $APP_HOME/$BIN_NAME

# Copy up the flag
COPY src/flag.txt $APP_HOME/flag.txt
RUN chown root:root $APP_HOME/flag.txt
RUN chmod 0444 $APP_HOME/flag.txt

# Copy up the banner
COPY src/banner.txt $APP_HOME/banner.txt
RUN chown root:root $APP_HOME/banner.txt
RUN chmod 0444 $APP_HOME/banner.txt

# Switch to our user
USER 1000

EXPOSE 10110

# Start server
ENTRYPOINT ["socat", "TCP-LISTEN:10110,reuseaddr,fork", "EXEC:'/home/ctf/ffpro',pty,stderr,setsid,sane"]

# You can build and start a testing copy of this container with something like:
# docker buildx build . --progress=plain -t test && docker run --rm -it -p 10110:10110 test

# Once built and started, you can connect to the service to test with something like:
# socat STDIO,raw,echo=0,escape=0x03 TCP:localhost:10110
