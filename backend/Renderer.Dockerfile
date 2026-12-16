FROM manimcommunity/manim:stable

USER root
RUN mkdir -p /input /output /tmp/matplotlib \
    && chown -R 1000:1000 /input /output /tmp
USER 1000:1000

ENV HOME=/tmp \
    MPLCONFIGDIR=/tmp/matplotlib
WORKDIR /tmp
