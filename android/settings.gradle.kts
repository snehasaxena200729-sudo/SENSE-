pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositories {
        google()
        mavenCentral()
        maven("https://jitpack.io") { content { includeGroupByRegex("cz\\.adaptech.*") } }     // Tesseract
    }
}
rootProject.name = "sense"
include(":app", ":installer")
