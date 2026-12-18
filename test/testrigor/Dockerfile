FROM php:8.2-apache-bookworm@sha256:0937763605b7a1fa3070dc0682fe367b5974e3eb6aba2d3a44bb5f8b3469c93f

RUN apt-get update \
	&& apt-get install -y --no-install-recommends libonig-dev libpng-dev libjpeg62-turbo-dev libfreetype6-dev libzip-dev libicu-dev \
	&& docker-php-ext-configure gd --with-freetype --with-jpeg \
	&& docker-php-ext-install -j2 mysqli mbstring gd zip intl \
	&& rm -rf /var/lib/apt/lists/*

ARG SOURCE_REVISION
LABEL org.opencontainers.image.revision=${SOURCE_REVISION}
COPY --chown=www-data:www-data . /var/www/html/
RUN mkdir -p /var/www/documents && chown www-data:www-data /var/www/documents
RUN printf 'date.timezone=UTC\nmemory_limit=256M\ndisplay_errors=Off\nlog_errors=On\n' > /usr/local/etc/php/conf.d/e2e.ini
