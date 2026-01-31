FROM alpine
RUN echo "Hello" > main.txt
ENTRYPOINT "/bin/sh"