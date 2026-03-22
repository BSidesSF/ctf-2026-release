FROM debian:latest

RUN apt update -y && \
apt install socat -y && \
apt clean -y

RUN useradd -m ctf -u1000

ADD bashrc /home/ctf/.bashrc

ADD flag.txt /home/ctf/

RUN chown -R root:ctf /home/ctf
RUN chmod 755 /home/ctf
RUN chmod 555 /home/ctf/.bashrc
run chmod 444 /home/ctf/flag.txt

USER 1000

ENTRYPOINT ["socat", "TCP-LISTEN:1994,reuseaddr,fork", "EXEC:'/bin/bash -li',pty,stderr,setsid,sane"]
