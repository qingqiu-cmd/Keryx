plugins {
    java
    id("org.jetbrains.intellij.platform") version "2.20.1"
}

group = "com.keryx"
version = "1.0.0"

repositories {
    mavenCentral()
    intellijPlatform {
        defaultRepositories()
    }
}

dependencies {
    intellijPlatform {
        intellijIdea("2023.3")
    }
    implementation("com.google.code.gson:gson:2.11.0")
}

java {
    toolchain {
        languageVersion.set(JavaLanguageVersion.of(17))
    }
}

intellijPlatform {
    pluginConfiguration {
        id = "com.keryx.plugin"
        name = "Keryx"
        version = project.version.toString()
        ideaVersion {
            sinceBuild = "233"
        }
    }
}
