FROM golang:1.25-alpine AS build
WORKDIR /src
COPY go.mod ./
COPY . .
RUN go mod tidy && go test ./... && CGO_ENABLED=0 go build -trimpath -o /out/coffee .
FROM alpine:3.23
RUN addgroup -S app && adduser -S -G app app
COPY --from=build /out/coffee /usr/local/bin/coffee
USER app
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/coffee"]
