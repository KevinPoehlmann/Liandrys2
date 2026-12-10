# syntax=docker/dockerfile:1

FROM node:26-alpine

WORKDIR /app
COPY package*.json ./
RUN npm install

COPY . /app

CMD ["npm", "run", "dev"]