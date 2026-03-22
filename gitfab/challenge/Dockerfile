FROM ruby:3.4.8

RUN apt-get update
RUN apt-get install -y net-tools ruby ruby-bundler ncat socat git

# Configuration
ENV HOST=0.0.0.0
ENV PORT=4567
ENV APP_ENV=production

# This is where everything lives
ENV APP_HOME=/app
WORKDIR $APP_HOME

# Copy the app
COPY src/ $APP_HOME
RUN find $APP_HOME -type f -exec chmod 0644 "{}" \;
RUN find $APP_HOME -type d -exec chmod 0755 "{}" \;
RUN chown -R root.root $APP_HOME

# Install gems
RUN bundle install

# Copy the git repo
COPY linjector/ /data
RUN find /data -type f -exec chmod 0644 "{}" \;
RUN find /data -type d -exec chmod 0755 "{}" \;
RUN mv /data/_git /data/.git
# RUN chown -R root.root /data

# Set the env
ENV REPO_PATH=/data

# Copy up the print_flag binary, and make sure the standard user can't access it
COPY flag.txt /home/ctf/flag.txt
RUN chmod 0644 /home/ctf/flag.txt

# Because of weird ownership
COPY gitconfig /home/ctf/.gitconfig

RUN useradd -r ctf -u 1000
USER 1000

# Start server
CMD ["ruby", "./app.rb"]
